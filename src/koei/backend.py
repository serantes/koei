"""Playback through the Apple Music web player, in a hidden web page."""

import json
import logging
import os
import time
import uuid
from importlib import resources

import shiboken6
from PySide6.QtCore import QObject, QStandardPaths, QTimer, QUrl, Signal
from PySide6.QtWebEngineCore import (
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineScript,
    QWebEngineSettings,
)
from PySide6.QtWebEngineWidgets import QWebEngineView

from .constants import (
    APP_NAME,
    APP_TITLE,
    DEFAULT_CACHE_SIZE,
    MAX_SUGGESTIONS,
    STATE_NONE,
    STATES_PLAYING,
)
from .i18n import i18nc

REQUEST_TIMEOUT_MS = 20000
# Waits before loading the page again when it fails; the last one is repeated.
RETRY_DELAYS_MS = (2000, 5000, 10000, 20000, 30000)
# Time for the page to load, and for its player to start afterwards.
LOAD_TIMEOUT_MS = 120000
START_TIMEOUT_MS = 30000
# The bridge says something several times in this time.
SILENCE_MS = 2000
# The page is not loaded again if it ends more times than these, unless it had
# been working for a while.
MAX_CRASHES = 5
HEALTHY_SECONDS = 300
# What Apple answers when it limits the requests.
BUSY_ERROR = "Too Many Requests"

logger = logging.getLogger(__name__)


def read_script(name):
    """Return the source of one of the scripts that run in the page."""
    return (resources.files(__package__) / "js" / name).read_text("utf-8")


class PlayerPage(QWebEnginePage):
    """Page of the web player; opens sign-in pop-ups in their own window."""

    message_received = Signal(str)

    def __init__(self, profile, prefix="", debug=False, parent=None):
        super().__init__(profile, parent)
        self.prefix = prefix
        self.debug = debug
        self.popups = []

    def createWindow(self, _window_type):
        """Create a window that shares the session of this page."""
        view = QWebEngineView()
        page = PlayerPage(self.profile(), debug=self.debug, parent=view)
        page.windowCloseRequested.connect(view.close)
        view.setPage(page)
        view.resize(600, 700)
        view.show()
        self.popups.append(view)
        return page

    def javaScriptConsoleMessage(self, _level, message, _line, _source):
        """Forward the messages of the bridge."""
        if self.prefix and message.startswith(self.prefix):
            self.message_received.emit(message[len(self.prefix):])
        elif self.debug:
            logger.debug("[web] %s", message)

    def close_popups(self):
        """Destroy the pop-up windows."""
        for view in self.popups:
            shiboken6.delete(view)
        self.popups.clear()


class PlayerView(QWebEngineView):
    """Window of the web player, which goes on playing when it is closed.

    The pictures of its page are only loaded while it is seen, because they
    take half of the memory.
    """

    def load_pictures(self, enabled):
        """Load the pictures of the page, also the previous ones, or stop."""
        # The sign-in windows have their own settings, since they are seen.
        self.settings().setAttribute(
            QWebEngineSettings.WebAttribute.AutoLoadImages, enabled)

    def showEvent(self, event):
        """Load the pictures that will be seen."""
        super().showEvent(event)
        self.load_pictures(True)

    def hideEvent(self, event):
        """Stop loading pictures."""
        super().hideEvent(event)
        self.load_pictures(False)

    def closeEvent(self, event):
        """Let the window be hidden, but keep the page.

        QWebEngineView discards its page here, and the music with it. The
        event is not ignored, because that would prevent the program from
        quitting.
        """
        event.accept()


class Backend(QObject):
    """Controls MusicKit in the web player.

    Signals:
        ready: The player has started, also when its page is loaded again, and
            whether the user is signed in.
        page_lost: There is no player until the next "ready". The state is
            still the last one.
        trouble: Why there is no player, until the next "ready".
        state_changed: State of the playback.
        queue_changed: Songs and position of the queue.
        restored: The queue of the previous session is ready. It has the
            positions of the songs that are "missing", because Apple has not
            given them, and the "error".
        support_checked: What the playback needs, and whether it is available.
        failed: Error for the user.
    """

    ready = Signal(bool)
    page_lost = Signal()
    trouble = Signal(str)
    state_changed = Signal(dict)
    # Not a dict, because Qt would copy all the songs for each receiver.
    queue_changed = Signal(object)
    restored = Signal(dict)
    support_checked = Signal(dict)
    failed = Signal(str)

    def __init__(self, url, user_agent="", debug=False,
                 cache_size=DEFAULT_CACHE_SIZE, parent=None):
        """Create the page of the web player and load it.

        Args:
            url: Address of the web player.
            user_agent: Identification of the browser, or "" for that of Qt.
            debug: Whether the messages of the page are written.
            cache_size: MB of disk for what the page downloads.
            parent: Parent object.
        """
        super().__init__(parent)
        self.url = QUrl(url)
        self.state = {}
        self.pending = {}
        self.next_id = 0
        self.has_player = False
        self.ready_time = 0
        # Whether there is a page, and whether its bridge has said something
        # since it was loaded.
        self.is_loaded = False
        self.was_heard = False
        self.failed_loads = 0
        self.crashes = 0
        self.check_timer = QTimer(self, singleShot=True)
        self.check_timer.timeout.connect(self._check_page)
        self.retry_timer = QTimer(self, singleShot=True)
        self.retry_timer.timeout.connect(self._load)

        # A named profile keeps the session between runs.
        self.profile = QWebEngineProfile(APP_NAME)
        self.profile.setPersistentStoragePath(os.path.join(
            QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.AppDataLocation), "web"))
        # Only now, because a change breaks the downloads in progress.
        self.profile.setHttpCacheMaximumSize(cache_size * 2**20)
        attributes = QWebEngineSettings.WebAttribute
        settings = self.profile.settings()
        settings.setAttribute(attributes.PluginsEnabled, True)
        settings.setAttribute(attributes.JavascriptCanOpenWindows, True)
        settings.setAttribute(attributes.PlaybackRequiresUserGesture, False)

        if user_agent:
            self.profile.setHttpUserAgent(user_agent)
        self._add_script("no-passkeys", read_script("no_passkeys.js"))
        if debug:
            self._add_script("debug", read_script("debug.js"))

        prefix = f"{uuid.uuid4().hex}:"
        self.view = PlayerView()
        self.view.setWindowTitle(f"Apple Music - {APP_TITLE}")
        self.view.resize(1100, 800)
        self.page = PlayerPage(self.profile, prefix, debug, self.view)
        self.page.message_received.connect(self._on_message)
        self.page.loadFinished.connect(self._on_load_finished)
        self.page.renderProcessTerminated.connect(self._on_crash)
        self.view.setPage(self.page)
        self.view.load_pictures(False)

        script = QWebEngineScript()
        script.setName("bridge")
        script.setSourceCode(
            read_script("bridge.js").replace("%PREFIX%", prefix))
        script.setInjectionPoint(
            QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        self.page.scripts().insert(script)
        self._load()

    def _add_script(self, name, source):
        """Run a script in every frame of every page, pop-ups included."""
        script = QWebEngineScript()
        script.setName(name)
        script.setSourceCode(source)
        script.setInjectionPoint(
            QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        script.setRunsOnSubFrames(True)
        self.profile.scripts().insert(script)

    def is_playing(self):
        """Return whether music is playing or about to."""
        return self.state.get("playback") in STATES_PLAYING

    def command(self, name, *args):
        """Run a playback command in the page."""
        self.page.runJavaScript(
            "window.__player && window.__player.command("
            f"{json.dumps(name)}, {json.dumps(args)})")

    def toggle(self):
        """Play or pause."""
        self.command("pause" if self.is_playing() else "play")

    def request(self, path, params, callback):
        """Call the Apple Music API; callback receives the reply."""
        self._ask("request", (path, params), callback)

    def request_lyrics(self, song_id, callback):
        """Ask for the lyrics of a song of the catalog.

        The callback receives a dictionary with "ttml", which may be empty, or
        with "error", also if the song has no lyrics.
        """
        self._ask("lyrics", (song_id,), callback)

    def request_suggestions(self, term, callback):
        """Ask for the searches that start like a term.

        The callback receives a dictionary with "terms", or with "error".
        """
        self._ask("suggestions", ({
            "term": term, "kinds": "terms", "limit": MAX_SUGGESTIONS},),
            callback)

    def write(self, method, path, params, content, callback):
        """Change something in the account of the user.

        Args:
            method: HTTP method.
            path: Path of the request.
            params: Parameters of the address.
            content: What is sent, or None.
            callback: Function that receives the reply, like that of
                request(). It may not have any item.
        """
        self._ask("write", (method, path, params, content), callback)

    def _ask(self, function, args, callback):
        """Call a function of the bridge that sends a reply."""
        self.next_id += 1
        request_id = self.next_id
        self.pending[request_id] = callback
        if not self.has_player:
            QTimer.singleShot(0, self, lambda: self._finish(
                request_id,
                {"error": i18nc("@info", "The web player is not ready")}))
            return
        self.page.runJavaScript(
            f"window.__player && window.__player.{function}("
            f"{', '.join(map(json.dumps, (request_id, *args)))})")
        QTimer.singleShot(
            REQUEST_TIMEOUT_MS,
            self,
            lambda: self._finish(
                request_id, {"error": i18nc("@info", "The request timed out")}
            ),
        )

    def shutdown(self):
        """Destroy the pages before their profile, as Qt requires."""
        self.check_timer.stop()
        self.retry_timer.stop()
        self.page.loadFinished.disconnect(self._on_load_finished)
        self.page.renderProcessTerminated.disconnect(self._on_crash)
        self.page.close_popups()
        shiboken6.delete(self.view)
        shiboken6.delete(self.profile)

    def _load(self):
        self.retry_timer.stop()
        self.is_loaded = self.was_heard = False
        self.page.load(self.url)
        self.check_timer.start(LOAD_TIMEOUT_MS)

    def _load_later(self, failures, reason):
        """Load the page again after a while, which grows with the failures."""
        self.check_timer.stop()
        self._lose_page()
        self.retry_timer.start(
            RETRY_DELAYS_MS[min(failures, len(RETRY_DELAYS_MS)) - 1])
        self.trouble.emit(reason)

    def _on_load_finished(self, is_loaded):
        # The user can also go to other pages in the window of the web player.
        self.is_loaded, self.was_heard = is_loaded, False
        if is_loaded:
            self.check_timer.start(START_TIMEOUT_MS)
        elif self.has_player:
            # Perhaps it is still there, if the page that failed was another.
            self.check_timer.start(SILENCE_MS)
        else:
            self._on_unreachable()

    def _check_page(self):
        """Load the page of the player again if there is no player in it."""
        if self.was_heard:
            return
        if self.is_loaded and self.view.isVisible():
            # The user is reading it.
            self.check_timer.start(START_TIMEOUT_MS)
            return
        self._on_unreachable()

    def _on_unreachable(self):
        self.failed_loads += 1
        self._load_later(self.failed_loads, i18nc(
            "@info", "Apple Music cannot be reached. Trying again…"))

    def _on_crash(self, status, code):
        logger.warning("The web player has ended: %s, %s", status.name, code)
        if (self.has_player
                and time.monotonic() - self.ready_time > HEALTHY_SECONDS):
            self.crashes = 0
        self.crashes += 1
        self._load_later(self.crashes, i18nc(
            "@info", "The web player has stopped. Starting it again…"))
        if self.crashes > MAX_CRASHES:
            self.retry_timer.stop()
            self.trouble.emit(i18nc(
                "@info", "The web player keeps stopping. Close Koei and start "
                "it again."))

    def _lose_page(self):
        """Tell that there is no player, if there was one."""
        if not self.has_player:
            return
        self.has_player = False
        self.page_lost.emit()
        self._fail_pending()
        if self.state:
            self.state = {
                **self.state, "playback": STATE_NONE, "canUndo": False,
                "canRedo": False}
            self.state_changed.emit(self.state)

    def _finish(self, request_id, reply):
        callback = self.pending.pop(request_id, None)
        if callback:
            callback(reply)

    def _fail_pending(self):
        """Answer the requests that were made to the previous page."""
        for request_id in list(self.pending):
            self._finish(
                request_id, {"error": i18nc("@info", "The page was reloaded")})

    @staticmethod
    def _explain(error):
        """Return an error for the user."""
        if error == BUSY_ERROR:
            return i18nc(
                "@info", "Apple Music has received too many requests. Try "
                "again in a few minutes.")
        return error

    def _on_message(self, text):
        self.was_heard = True
        message = json.loads(text)
        kind, data = message["kind"], message["data"]
        if kind == "state":
            self.state = data
            self.state_changed.emit(data)
        elif kind == "queue":
            self.queue_changed.emit(data)
        elif kind == "reply":
            if "error" in data:
                data["error"] = self._explain(data["error"])
            self._finish(data["id"], data)
        elif kind == "ready":
            self.retry_timer.stop()
            self.has_player = True
            self.ready_time = time.monotonic()
            self.failed_loads = 0
            self._fail_pending()
            self.ready.emit(data["authorized"])
        elif kind == "restored":
            self.restored.emit(data)
        elif kind == "support":
            self.support_checked.emit(data)
        elif kind == "resumed":
            logger.warning("Playback stopped by itself; resuming: %s", data)
        elif kind == "stuck":
            self.failed.emit(
                i18nc("@info", "The playback cannot continue: %1", data)
            )
        elif kind == "error":
            self.failed.emit(self._explain(data))

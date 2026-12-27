"""Playback through the Apple Music web player, in a hidden web page."""

import json
import logging
import os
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

from .constants import APP_NAME, APP_TITLE, STATES_PLAYING
from .i18n import i18nc

REQUEST_TIMEOUT_MS = 20000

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
    """Window of the web player, which goes on playing when it is closed."""

    def closeEvent(self, event):
        """Let the window be hidden, but keep the page.

        QWebEngineView discards its page here, and the music with it. The
        event is not ignored, because that would prevent the program from
        quitting.
        """
        event.accept()


class Backend(QObject):
    """Controls MusicKit in the web player."""

    ready = Signal(bool)
    state_changed = Signal(dict)
    queue_changed = Signal(dict)
    support_checked = Signal(dict)
    failed = Signal(str)

    def __init__(self, url, user_agent="", debug=False, parent=None):
        super().__init__(parent)
        self.state = {}
        self.pending = {}
        self.next_id = 0

        # A named profile keeps the session between runs.
        self.profile = QWebEngineProfile(APP_NAME)
        self.profile.setPersistentStoragePath(os.path.join(
            QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.AppDataLocation), "web"))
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
        self.view.setPage(self.page)

        script = QWebEngineScript()
        script.setName("bridge")
        script.setSourceCode(
            read_script("bridge.js").replace("%PREFIX%", prefix))
        script.setInjectionPoint(
            QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        self.page.scripts().insert(script)
        self.page.load(QUrl(url))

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

    def _ask(self, function, args, callback):
        """Call a function of the bridge that sends a reply."""
        self.next_id += 1
        request_id = self.next_id
        self.pending[request_id] = callback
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
        self.page.close_popups()
        shiboken6.delete(self.view)
        shiboken6.delete(self.profile)

    def _finish(self, request_id, reply):
        callback = self.pending.pop(request_id, None)
        if callback:
            callback(reply)

    def _on_message(self, text):
        message = json.loads(text)
        kind, data = message["kind"], message["data"]
        if kind == "state":
            self.state = data
            self.state_changed.emit(data)
        elif kind == "queue":
            self.queue_changed.emit(data)
        elif kind == "reply":
            self._finish(data["id"], data)
        elif kind == "ready":
            # The page was loaded again, so older requests get no reply.
            for request_id in list(self.pending):
                self._finish(
                    request_id,
                    {"error": i18nc("@info", "The page was reloaded")},
                )
            self.ready.emit(data["authorized"])
        elif kind == "support":
            self.support_checked.emit(data)
        elif kind == "resumed":
            logger.warning("Playback stopped by itself; resuming: %s", data)
        elif kind == "stuck":
            self.failed.emit(
                i18nc("@info", "The playback cannot continue: %1", data)
            )
        elif kind == "error":
            self.failed.emit(data)

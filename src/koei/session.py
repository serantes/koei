"""Queue and position, which are kept to go on with them the next time."""

import json
import logging
from pathlib import Path

from PySide6.QtCore import QObject, QStandardPaths, QTimer

from .constants import REPEAT_NONE
from .utils import write_file

# In case the program does not have the chance to save them when it ends.
SAVE_INTERVAL_MS = 10000
KEEP_SETTING = "session/keepQueue"
RESUME_SETTING = "session/resume"

logger = logging.getLogger(__name__)


def session_path():
    """Return the file where the session is kept."""
    return Path(QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.AppDataLocation), "queue.json")


def parse_session(session):
    """Check a session and return it, or None if it has no songs."""
    songs = [(str(song["id"]), str(song["catalogId"]))
             for song in session["songs"]]
    if not songs:
        return None
    return {
        "songs": songs, "position": int(session["position"]),
        "time": float(session["time"]), "playing": bool(session["playing"]),
        "repeat": int(session["repeat"]),
        "authorized": session["authorized"]}


def load_session():
    """Return the saved session, or None if there is none."""
    try:
        return parse_session(json.loads(session_path().read_text("utf-8")))
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError, KeyError):
        logger.warning("The previous queue could not be read", exc_info=True)
        return None


class Session(QObject):
    """Saves the queue of the player and restores it when it starts.

    Attributes:
        keep_queue: Whether the queue is saved for the next time.
        resume: Whether the music goes on when the program starts, if it was
            playing. Otherwise, the restored queue waits for the user.
        restoring: Whether the queue of the previous run has still to appear.
    """

    def __init__(self, backend, settings, parent=None):
        super().__init__(parent)
        self.backend = backend
        self.settings = settings
        self.keep_queue = settings.value(KEEP_SETTING, True, bool)
        self.resume = settings.value(RESUME_SETTING, True, bool)
        self.queue = {"position": -1, "items": []}
        self.saved = None
        self.waiting = None
        # The queue is empty until it is restored, and that must not be saved.
        self.has_queue = False
        self.restoring = self.keep_queue and load_session() is not None
        backend.ready.connect(self._on_ready)
        backend.state_changed.connect(self._on_state)
        backend.queue_changed.connect(self._on_queue)
        backend.failed.connect(self._on_failed)
        timer = QTimer(self, interval=SAVE_INTERVAL_MS)
        timer.timeout.connect(self.save)
        timer.start()

    def set_options(self, keep_queue, resume):
        """Change what is done the next time that the program starts."""
        self.keep_queue, self.resume = keep_queue, resume
        self.settings.setValue(KEEP_SETTING, keep_queue)
        self.settings.setValue(RESUME_SETTING, resume)
        if keep_queue:
            self.save()
            return
        self.saved = None
        try:
            session_path().unlink(missing_ok=True)
        except OSError:
            logger.warning("The saved queue could not be removed",
                           exc_info=True)

    def _current(self):
        """Return the session as it is now, or None if it is not known."""
        state = self.backend.state
        if not self.has_queue or not state:
            return None
        item = state["item"]
        return {
            "songs": [{"id": song["id"],
                       "catalogId": song["catalogId"] or song["id"]}
                      for song in self.queue["items"]],
            "position": self.queue["position"],
            "time": state["position"] if item else 0,
            "playing": self.backend.is_playing(),
            "repeat": state["repeat"],
            "authorized": state["authorized"]}

    def save(self):
        """Save the session, if it has changed and the user wants it."""
        session = self._current()
        if not self.keep_queue or not session or session == self.saved:
            return
        error = write_file(session_path(), json.dumps(session))
        if error:
            logger.warning("The queue could not be saved: %s", error)
        else:
            self.saved = session

    def _on_ready(self, _authorized):
        """Restore the queue, also when the page is loaded again."""
        session = self._current()
        if session:
            # The program goes on, so the options do not matter.
            self.save()
            self.waiting = parse_session(session)
        elif not self.waiting and self.keep_queue:
            self.waiting = load_session()
            if self.waiting and not self.resume:
                self.waiting["playing"] = False
        self.has_queue = False

    def _on_state(self, state):
        session = self.waiting
        # The songs of the library cannot be played before signing in.
        if not session or (
                session["authorized"] and not state["authorized"]):
            return
        self.waiting = None
        if self.has_queue:
            return
        ids, catalog_ids = zip(*session["songs"])
        if session["repeat"] != REPEAT_NONE:
            self.backend.command("repeat", session["repeat"])
        self.backend.command(
            "restore", ids, catalog_ids, session["position"],
            session["time"], session["playing"])

    def _on_queue(self, queue):
        self.queue = queue
        if queue["items"]:
            self.has_queue = True
            self.restoring = False

    def _on_failed(self, _error):
        # While it waits for the account, the error is about something else.
        if not self.waiting:
            self.restoring = False

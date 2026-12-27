"""Queue and position, which are kept to go on with them the next time."""

import json
import logging
from pathlib import Path

from PySide6.QtCore import (
    QIODevice,
    QObject,
    QSaveFile,
    QStandardPaths,
    QTimer,
)

from .constants import REPEAT_NONE

# In case the program does not have the chance to save them when it ends.
SAVE_INTERVAL_MS = 10000

logger = logging.getLogger(__name__)


def session_path():
    """Return the file where the session is kept."""
    return Path(QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.AppDataLocation), "queue.json")


def load_session():
    """Return the saved session, or None if there is none."""
    try:
        session = json.loads(session_path().read_text("utf-8"))
        songs = [(str(song["id"]), str(song["catalogId"]))
                 for song in session["songs"]]
        if not songs:
            return None
        return {
            "songs": songs, "position": int(session["position"]),
            "time": float(session["time"]), "playing": session["playing"],
            "repeat": int(session["repeat"]),
            "authorized": session["authorized"]}
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError, KeyError):
        logger.warning("The previous queue could not be read", exc_info=True)
        return None


class Session(QObject):
    """Saves the queue of the player and restores it when it starts."""

    def __init__(self, backend, parent=None):
        super().__init__(parent)
        self.backend = backend
        self.queue = {"position": -1, "items": []}
        self.saved = None
        self.waiting = None
        # The queue is empty until it is restored, and that must not be saved.
        self.has_queue = False
        backend.ready.connect(self._on_ready)
        backend.state_changed.connect(self._on_state)
        backend.queue_changed.connect(self._on_queue)
        timer = QTimer(self, interval=SAVE_INTERVAL_MS)
        timer.timeout.connect(self.save)
        timer.start()

    def save(self):
        """Save the session, if it has changed."""
        state = self.backend.state
        if not self.has_queue or not state:
            return
        item = state["item"]
        session = {
            "songs": [{"id": song["id"],
                       "catalogId": song["catalogId"] or song["id"]}
                      for song in self.queue["items"]],
            "position": self.queue["position"],
            "time": state["position"] if item else 0,
            "playing": self.backend.is_playing(),
            "repeat": state["repeat"],
            "authorized": state["authorized"]}
        if session == self.saved:
            return
        path = session_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        file = QSaveFile(str(path))
        if (file.open(QIODevice.OpenModeFlag.WriteOnly)
                and file.write(json.dumps(session).encode()) >= 0
                and file.commit()):
            self.saved = session
        else:
            logger.warning("The queue could not be saved: %s",
                           file.errorString())

    def _on_ready(self, _authorized):
        """Restore the queue, also when the page is loaded again."""
        self.save()
        self.has_queue = False
        self.waiting = load_session()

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
            session["time"], bool(session["playing"]))

    def _on_queue(self, queue):
        self.queue = queue
        if queue["items"]:
            self.has_queue = True

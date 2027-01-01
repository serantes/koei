"""Queue and position, which are kept to go on with them the next time."""

import json
import logging
from collections import defaultdict, deque
from pathlib import Path

from PySide6.QtCore import QObject, QStandardPaths, QTimer

from .constants import REPEAT_NONE, STATE_PLAYING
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


def merge_songs(songs, original, missing):
    """Put the songs that have not been restored in their places.

    Each one goes after the song that it had before, wherever that is now.

    Args:
        songs: Songs of the queue, as pairs of identifiers.
        original: Songs of the session that is being restored.
        missing: Rows of the original ones that may not be in the queue.

    Returns:
        The songs, each one with its row in the queue and in the original
        session, which are None if it is not there.
    """
    # The queue may have a song several times, or its version of the catalog.
    rows = defaultdict(deque)
    for row, (song_id, _catalog_id) in enumerate(songs):
        rows[song_id].append(row)
    original_rows = {}
    following = defaultdict(list)
    last = None
    for original_row, song in enumerate(original):
        row = next((rows[name].popleft() for name in song if rows[name]), None)
        if row is not None:
            original_rows[row] = original_row
            last = row
        elif original_row in missing:
            following[last].append((song, None, original_row))
    merged = following[None]
    for row, song in enumerate(songs):
        merged += [(song, row, original_rows.get(row)), *following[row]]
    return merged


class Session(QObject):
    """Saves the queue of the player and restores it when it starts.

    The songs arrive in groups, and some may not arrive if Apple does not
    answer. Those are always saved too, so that they are not lost.

    Attributes:
        keep_queue: Whether the queue is saved for the next time.
        resume: Whether the music goes on when the program starts, if it was
            playing. Otherwise, the restored queue waits for the user.
        restoring: Whether the previous queue has still to appear.
        needs_account: Whether it waits for the user to sign in.
        missing_count: Number of songs that could not be restored. They are
            kept for the next time.
    """

    def __init__(self, backend, settings, parent=None):
        super().__init__(parent)
        self.backend = backend
        self.settings = settings
        self.keep_queue = settings.value(KEEP_SETTING, True, bool)
        self.resume = settings.value(RESUME_SETTING, True, bool)
        self.queue = {"position": -1, "items": []}
        self.saved = None
        self.is_ready = False
        # Session that is waiting for the player or for the account.
        self.waiting = None
        # Session that the player is restoring, with the rows of the songs
        # that may not be in the queue, and whether its current song is.
        self.original = None
        self.missing = set()
        self.is_placed = True
        self.missing_count = 0
        # The queue is empty until it is restored, and that must not be saved.
        self.has_queue = False
        self.restoring = self.keep_queue and load_session() is not None
        self.needs_account = False
        backend.ready.connect(self._on_ready)
        backend.page_lost.connect(self._on_page_lost)
        backend.state_changed.connect(self._on_state)
        backend.queue_changed.connect(self._on_queue)
        backend.restored.connect(self._on_restored)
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
            return self.original or self.waiting
        songs = [(song["id"], song["catalogId"] or song["id"])
                 for song in self.queue["items"]]
        session = {
            "songs": songs, "position": self.queue["position"],
            "time": state["position"] if state["item"] else 0,
            "playing": self.backend.is_playing(),
            "repeat": state["repeat"], "authorized": state["authorized"]}
        if not self.original:
            return session
        merged = merge_songs(songs, self.original["songs"], self.missing)
        session["songs"] = [song for song, _row, _original_row in merged]
        if self.is_placed:
            rows = [row for _song, row, _original_row in merged]
            wanted = session["position"]
        else:
            rows = [original_row for _song, _row, original_row in merged]
            wanted = self.original["position"]
            session.update(time=self.original["time"],
                           playing=self.original["playing"])
        session["position"] = rows.index(wanted) if wanted in rows else -1
        return session

    def save(self):
        """Save the session, if it has changed and the user wants it."""
        session = self._current()
        if (not self.keep_queue or not self.has_queue or not session
                or session == self.saved):
            return
        error = write_file(session_path(), json.dumps({
            **session, "songs": [
                {"id": song_id, "catalogId": catalog_id}
                for song_id, catalog_id in session["songs"]]}))
        if error:
            logger.warning("The queue could not be saved: %s", error)
        else:
            self.saved = session

    def _on_page_lost(self):
        """Keep the session, to restore it when the page is loaded again."""
        self.save()
        session = self._current()
        self.waiting = session if session and session["songs"] else None
        self._forget_original()
        self.queue = {"position": -1, "items": []}
        self.has_queue = self.is_ready = False
        self.restoring = self.waiting is not None

    def _on_ready(self, _authorized):
        """Prepare the restoration, also when the page is loaded again."""
        if self.is_ready:
            self._on_page_lost()
        self.is_ready = True
        # If the program goes on, the options do not matter.
        if not self.waiting and self.keep_queue:
            self.waiting = load_session()
            if self.waiting and not self.resume:
                self.waiting["playing"] = False

    def _on_state(self, state):
        if state["playback"] == STATE_PLAYING:
            self.is_placed = True
        session = self.waiting
        # The songs of the library cannot be played before signing in.
        self.needs_account = bool(
            session and session["authorized"] and not state["authorized"]
            and not self.has_queue)
        if not self.is_ready or not session or self.needs_account:
            return
        self.waiting = None
        if self.has_queue:
            return
        self.original = session
        self.missing = set(range(len(session["songs"])))
        self.is_placed = False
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
        elif self.has_queue:
            # The user does not want its songs, nor those that are missing.
            self._forget_original()

    def _on_restored(self, result):
        self.restoring = False
        if not self.original:
            return
        self.missing = set(result["missing"])
        if self.original["position"] not in self.missing:
            self.is_placed = True
        self.missing_count = len(self.missing)
        if self.missing:
            logger.warning("%d songs of the queue could not be restored: %s",
                           self.missing_count, result["error"])
        else:
            self._forget_original()

    def _forget_original(self):
        self.original = None
        self.missing = set()
        self.is_placed = True
        self.missing_count = 0

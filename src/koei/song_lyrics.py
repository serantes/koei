"""Lyrics of the song that is playing, and what the user decides about them."""

import threading
import time

from PySide6.QtCore import QObject, QTimer, Signal

from .constants import STATE_PLAYING
from .i18n import i18nc
from .lyrics import online, romanizer, store
from .lyrics.lmdb_database import DatabaseError
from .lyrics.text import Lyrics, is_japanese_or_korean, parse
from .tasks import Tasks

# The delay avoids a search for each song that is skipped.
SEARCH_DELAY_MS = 2000
RETRY_DELAY_MS = 30000
MAX_ANSWERS = 200
LINE_INTERVAL_MS = 200
STORE_ERRORS = (DatabaseError, OSError, ValueError, KeyError)

# The library must not open the dictionary twice at the same time.
_dictionary_lock = threading.Lock()


def _romanize(texts):
    with _dictionary_lock:
        return romanizer.romanize(texts)


class SongLyrics(QObject):
    """Finds the lyrics of the current song and follows its position.

    Those that the user has saved come first, and then those of the online
    services, by the name of the song that the user has chosen if there is one.

    Signals:
        song_changed: Another song is playing, or none.
        changed: The lyrics, or what is known about them, have changed.
        line_changed: Number of the line being sung, or -1.
    """

    song_changed = Signal()
    changed = Signal()
    line_changed = Signal(int)

    def __init__(self, backend, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.online = settings.value("lyrics/online", True, bool)
        self.romanized = settings.value("lyrics/romanized", False, bool)
        self.active = False
        self.song = None
        self.item = None
        self.saved_text = ""
        self.choice = None
        self.store_error = ""
        self.search_error = ""
        self.text = ""
        self.source = ""
        self.original = self.lyrics = Lyrics([], [])
        self.line = -1
        self.answers = {}
        self.pending = set()
        self.position = 0
        self.moved = 0
        self.playing = False
        self.tasks = Tasks(self)
        self.search_timer = QTimer(self, singleShot=True)
        self.search_timer.timeout.connect(self._search)
        self.line_timer = QTimer(self, interval=LINE_INTERVAL_MS)
        self.line_timer.timeout.connect(self._update_line)
        backend.state_changed.connect(self._on_state)

    @property
    def can_romanize(self):
        """Whether the lyrics are in Japanese or Korean."""
        return is_japanese_or_korean(self.original.text)

    @property
    def searching(self):
        """Whether the lyrics are still being searched for."""
        key = self._request_key()
        return bool(key) and key not in self.answers and not self.search_error

    def set_active(self, active):
        """Tell whether the lyrics are visible; otherwise nothing is done."""
        self.active = active
        self._update()

    def set_online(self, enabled):
        """Allow or forbid the online services."""
        self.online = enabled
        self.settings.setValue("lyrics/online", enabled)
        self._update()

    def set_romanized(self, enabled):
        """Show the lyrics in Latin letters, or as they are."""
        self.romanized = enabled
        self.settings.setValue("lyrics/romanized", enabled)
        self._show()

    def save(self, song, text):
        """Save the lyrics of a song, or forget them; return an error or ''."""
        return self._store(store.save_lyrics, song, text)

    def save_choice(self, song, choice):
        """Save the online song for another one; return an error or ''."""
        return self._store(store.save_choice, song, choice)

    def search_songs(self, words, callback):
        """Search online; callback receives songs and errors, and an error."""
        self.tasks.run(lambda: online.search_songs(words), callback)

    def _store(self, save, song, value):
        try:
            save(song, value)
        except STORE_ERRORS as error:
            return str(error)
        if song == self.song:
            self._load()
            self._update()
        return ""

    def _load(self):
        self.saved_text, self.choice, self.store_error = "", None, ""
        self.search_error = ""
        if not self.song:
            return
        try:
            self.saved_text = store.load_lyrics(self.song) or ""
            self.choice = store.load_choice(self.song)
        except STORE_ERRORS as error:
            self.store_error = i18nc(
                "@info", "The saved lyrics could not be read: %1", error
            )

    def _on_state(self, state):
        item = state["item"]
        song = {"title": item["title"], "artists": item["artist"],
                "album": item["album"]} if item and item["title"] else None
        self.playing = state["playback"] == STATE_PLAYING
        # The player only tells whole seconds.
        if state["position"] != self.position or not self.playing:
            self.position = state["position"]
            self.moved = time.monotonic()
        is_new = song != self.song
        # The length may arrive later than the title.
        is_different = item != self.item
        self.item = item
        if is_new:
            self.song = song
            self._load()
            self.song_changed.emit()
        if is_new or is_different:
            self._update()
        self._update_line()

    def _request_key(self):
        """Return what identifies the online search, or None without one."""
        if (not self.online or not self.active or not self.song
                or self.saved_text):
            return None
        if self.choice:
            return self.choice["source"], self.choice["id"]
        if not self.song["artists"] or not self.item["duration"]:
            return None
        return (self.song["title"], self.song["artists"],
                round(self.item["duration"]))

    def _update(self):
        """Choose the lyrics and, if there are none, search for them."""
        key = self._request_key()
        self.text, self.source = self.saved_text, ""
        self.search_timer.stop()
        if key in self.answers:
            self.text, self.source = self.answers[key]
        elif key:
            self.search_timer.start(SEARCH_DELAY_MS if not self.choice else 0)
        self._show()

    def _search(self):
        key = self._request_key()
        if not key or key in self.pending:
            return
        self.pending.add(key)
        choice = self.choice
        song = {
            "title": choice["title"] if choice else self.song["title"],
            "artists": choice["artist"] if choice else self.song["artists"],
            "album": self.song["album"],
            "length": self.item["duration"]}

        def on_lyrics(result, error):
            self.pending.discard(key)
            if not error:
                self.answers[key] = (result[0] or "", result[1] or "")
                if len(self.answers) > MAX_ANSWERS:
                    del self.answers[next(iter(self.answers))]
            if key != self._request_key():
                return
            self.search_error = error
            if error:
                self.search_timer.start(RETRY_DELAY_MS)
                self.changed.emit()
            else:
                self._update()

        self.tasks.run(
            lambda: online.find_lyrics(song, choice=choice), on_lyrics)

    def _show(self):
        """Parse the lyrics, and romanize them if the user wants it."""
        original = self.original = self.lyrics = parse(self.text)
        if self.romanized and self.active and self.can_romanize:
            def on_texts(texts, error):
                if original is not self.original or not self.romanized:
                    return
                if error:
                    self.store_error = i18nc(
                        "@info", "The lyrics could not be romanized: %1", error
                    )
                else:
                    self.lyrics = Lyrics(texts, original.times)
                self.changed.emit()

            self.tasks.run(lambda: _romanize(original.lines), on_texts)
        self.changed.emit()
        self.line = -1
        self.line_changed.emit(-1)
        if self.active and original.times:
            self.line_timer.start()
        else:
            self.line_timer.stop()
        self._update_line()

    def _update_line(self):
        if not self.active or not self.original.times:
            return
        position = self.position
        if self.playing:
            position += min(time.monotonic() - self.moved, 1)
        line = self.original.line_at(position)
        if line != self.line:
            self.line = line
            self.line_changed.emit(line)

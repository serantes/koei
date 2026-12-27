"""Lyrics of the song that is playing, and what the user decides about them."""

import logging
import threading
import time

from PySide6.QtCore import QObject, QTimer, Signal

from .constants import STATE_PLAYING
from .i18n import i18nc, language
from .lyrics import online, romanizer, store, translator, ttml
from .lyrics.lmdb_database import DatabaseError
from .lyrics.text import Lyrics, is_japanese_or_korean, parse
from .tasks import Tasks

# The delay avoids a search for each song that is skipped.
SEARCH_DELAY_MS = 2000
RETRY_DELAY_MS = 30000
MAX_ANSWERS = 200
APPLE_MUSIC = "Apple Music"
LINE_INTERVAL_MS = 200
# Ways of showing the lyrics; without any, they are shown as they are.
TRANSLATE, ROMANIZE = "translate", "romanize"
MODE_SETTING = "lyrics/mode"
LANGUAGE_SETTING = "lyrics/language"
STORE_ERRORS = (DatabaseError, OSError, ValueError, KeyError)

# The library must not open the dictionary twice at the same time.
_dictionary_lock = threading.Lock()
# Nor the translations.
_translations_lock = threading.Lock()

logger = logging.getLogger(__name__)


def _romanize(texts):
    with _dictionary_lock:
        return romanizer.romanize(texts)


def choice_id(choice):
    """Return what identifies a chosen song, or None without a choice."""
    return (choice["source"], choice["id"]) if choice else None


def catalog_id(item):
    """Return the identifier of a song in the catalog, or ""."""
    # The songs of the catalog have it as their own.
    return item["catalogId"] or (item["id"] if item["id"].isdigit() else "")


def _translate(lines, target):
    """Return the saved translation, or ask for it and save it."""
    try:
        with _translations_lock:
            texts = store.load_translation(lines, target)
        if texts and len(texts) == len(lines):
            return texts
    except STORE_ERRORS:
        logger.warning("A translation could not be read", exc_info=True)
    texts = translator.translate(lines, target)
    try:
        with _translations_lock:
            store.save_translation(lines, target, texts)
    except STORE_ERRORS:
        logger.warning("A translation could not be saved", exc_info=True)
    return texts


class SongLyrics(QObject):
    """Finds the lyrics of the current song and follows its position.

    Those that the user has saved come first, then those of Apple Music, and
    then those of the online services. If the user has chosen a song of these
    services, only they are asked, by its name. All the lyrics are cached, so
    they are only searched for again if the user chooses a song, and then the
    ones that they replace can be restored. Those that were cached from the
    online services also give way to Apple Music's.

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
        self.backend = backend
        self.settings = settings
        self.online = settings.value("lyrics/online", True, bool)
        # Previous versions could only romanize.
        romanized = settings.value("lyrics/romanized", False, bool)
        self.mode = settings.value(
            MODE_SETTING, ROMANIZE if romanized else "", str)
        self.chosen_language = settings.value(LANGUAGE_SETTING, "", str)
        self.active = False
        self.song = None
        self.item = None
        self.saved_text = ""
        self.choice = None
        self.store_error = ""
        self.search_error = ""
        self.mode_error = ""
        self.notice = ""
        self.text = ""
        self.source = ""
        self.original = self.lyrics = Lyrics([], [])
        self.line = -1
        # Whether the lyrics come from the cache, and there are previous ones.
        self.cached = False
        self.can_restore = False
        self.just_found = False
        # Lyrics found for each song, or None, and searches without any.
        self.found = {}
        self.missing = set()
        # Songs for which Apple Music has not given better lyrics.
        self.not_in_apple = set()
        # Songs whose lyrics have to be downloaded even if they are cached.
        self.refresh = set()
        self.pending = set()
        # The lines of the lyrics that have been translated or romanized.
        self.adapted = {}
        self.adapting = set()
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
    def target_language(self):
        """Code of the language to which the lyrics are translated."""
        if self.chosen_language in translator.LANGUAGES:
            return self.chosen_language
        return language()

    @property
    def translating(self):
        """Whether the translation has not arrived yet."""
        return self.mode == TRANSLATE and self._mode_key() in self.adapting

    @property
    def searching(self):
        """Whether the lyrics are still being searched for."""
        key = self._request_key()
        if (key and self.text and not self.choice
                and key[0] not in self.refresh):
            return False  # Apple Music may have others, but these are shown.
        return bool(key) and key not in self.missing and not self.search_error

    def set_active(self, active):
        """Tell whether the lyrics are visible; otherwise nothing is done."""
        self.active = active
        self._update()

    def set_online(self, enabled):
        """Allow or forbid the online services."""
        self.online = enabled
        self.settings.setValue("lyrics/online", enabled)
        self._update()

    def set_mode(self, mode):
        """Show the lyrics translated, in Latin letters, or as they are.

        Args:
            mode: TRANSLATE, ROMANIZE or "".
        """
        self.mode = mode
        self.settings.setValue(MODE_SETTING, mode)
        self._show()

    def set_language(self, code):
        """Choose the language of the translations; "" is the program's."""
        if code == self.chosen_language:
            return
        self.chosen_language = code
        self.settings.setValue(LANGUAGE_SETTING, code)
        self._show()

    def save(self, song, text):
        """Save the lyrics of a song, or forget them; return an error or ''."""
        return self._store(store.save_lyrics, song, text)

    def save_choice(self, song, choice):
        """Save the online song for another one; return an error or ''.

        Its lyrics are downloaded, even if they are cached.
        """
        key = self._song_key(song)
        was_refreshing = key in self.refresh
        self.refresh.add(key)
        self.missing.discard((key, choice_id(choice)))
        error = self._store(store.save_choice, song, choice)
        if error and not was_refreshing:
            self.refresh.discard(key)
        return error

    def has_found(self, song):
        """Return whether there are lyrics that a search would replace."""
        return bool(self._found_for(song))

    def restore(self):
        """Exchange the lyrics of the song and the ones that they replaced."""
        if not self.can_restore:
            return
        found = self._found_for(self.song)
        found = {"current": found["previous"], "previous": found["current"]}
        self.refresh.discard(self._song_key(self.song))
        self._save_found(self.song, found)
        error = self._store(
            store.save_choice, self.song, found["current"]["choice"])
        if error:
            self.store_error = i18nc(
                "@info", "The choice could not be saved: %1", error)
            self.changed.emit()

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
        self.search_error = self.notice = ""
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
            self.just_found = False
            self._load()
            self.song_changed.emit()
        if is_new or is_different:
            self._update()
        self._update_line()

    def _song_key(self, song):
        return tuple(song[field] for field in store.SONG_FIELDS)

    def _found_for(self, song):
        """Return the lyrics found before for a song, or None."""
        key = self._song_key(song)
        if key not in self.found:
            try:
                found = store.load_found(song)
            except STORE_ERRORS:
                logger.warning("The cached lyrics could not be read",
                               exc_info=True)
                found = None
            self._remember(key, found)
        return self.found[key]

    def _remember(self, key, found):
        self.found[key] = found
        if len(self.found) > MAX_ANSWERS:
            del self.found[next(iter(self.found))]

    def _save_found(self, song, found):
        self._remember(self._song_key(song), found)
        try:
            store.save_found(song, found)
        except STORE_ERRORS:
            # They are still kept until the program ends.
            logger.warning("The lyrics could not be cached", exc_info=True)

    def _request_key(self):
        """Return what identifies the online search, or None without one."""
        if (not self.online or not self.active or not self.song
                or self.saved_text):
            return None
        if not self.choice and (
                not self.song["artists"] or not self.item["duration"]):
            return None
        song = self._song_key(self.song)
        found = self._found_for(self.song)
        if (found and song not in self.refresh
                and choice_id(found["current"]["choice"])
                == choice_id(self.choice)
                and not (self._can_ask_apple()
                         and self._is_replaceable(found))):
            return None
        return song, choice_id(self.choice)

    def _can_ask_apple(self):
        """Return whether Apple Music may have the lyrics of the song."""
        return (not self.choice and bool(catalog_id(self.item))
                and self._song_key(self.song) not in self.not_in_apple)

    @staticmethod
    def _is_replaceable(found):
        """Return whether the lyrics of Apple Music have not been seen.

        If they are the previous ones, the user prefers the others.
        """
        return all(lyrics["source"] != APPLE_MUSIC
                   for lyrics in found.values() if lyrics)

    def _update(self):
        """Choose the lyrics and, if they are not known, search for them."""
        self.text, self.source = self.saved_text, ""
        self.cached = self.can_restore = False
        if self.song and not self.saved_text:
            found = self._found_for(self.song)
            if found:
                self.text = found["current"]["text"]
                self.source = found["current"]["source"]
                self.cached = not self.just_found
                self.can_restore = bool(found["previous"])
        key = self._request_key()
        self.search_timer.stop()
        if key and key not in self.missing:
            is_urgent = self.choice or key[0] in self.refresh
            self.search_timer.start(0 if is_urgent else SEARCH_DELAY_MS)
        self._show()

    def _search(self):
        key = self._request_key()
        if not key or key in self.pending:
            return
        self.pending.add(key)
        song, choice = self.song, self.choice
        refreshing = key[0] in self.refresh
        words = {
            "title": choice["title"] if choice else song["title"],
            "artists": choice["artist"] if choice else song["artists"],
            "album": song["album"],
            "length": self.item["duration"]}

        def on_lyrics(result, error):
            self.pending.discard(key)
            if refreshing and key[0] not in self.refresh:
                return  # The user has restored the previous ones.
            is_current = self.song and self._song_key(self.song) == key[0]
            if is_current and choice_id(self.choice) != key[1]:
                return  # The user has chosen another song.
            if error:
                if key == self._request_key():
                    self.search_error = error
                    self.search_timer.start(RETRY_DELAY_MS)
                    self.changed.emit()
                return
            kept = self._keep(song, choice, *result)
            if is_current:
                self._load()
                self.just_found = not kept
                if kept:
                    self.notice = i18nc(
                        "@info",
                        "The chosen song has no lyrics, so the ones that you "
                        "had are kept.")
                self._update()

        def search_online():
            self.tasks.run(
                lambda: online.find_lyrics(words, choice=choice), on_lyrics)

        def on_apple(reply):
            text = self._read_apple(reply)
            found = None if refreshing else self._found_for(song)
            if found and parse(found["current"]["text"]).times and (
                    not parse(text).times):
                text = ""  # The ones that follow the song are better.
            if text:
                on_lyrics((text, APPLE_MUSIC), "")
                return
            self.not_in_apple.add(key[0])
            if found or not self.online:
                self.pending.discard(key)
                self._update()
            else:
                search_online()

        if self._can_ask_apple():
            self.backend.request_lyrics(catalog_id(self.item), on_apple)
        else:
            search_online()

    @staticmethod
    def _read_apple(reply):
        """Return the lyrics of a reply of Apple Music, or ""."""
        if reply.get("error"):
            # Also when the song has no lyrics.
            logger.info("No lyrics from Apple Music: %s", reply["error"])
            return ""
        try:
            return ttml.to_lrc(reply["ttml"]) if reply["ttml"] else ""
        except ValueError:
            logger.warning("The lyrics of Apple Music could not be read",
                           exc_info=True)
            return ""

    def _keep(self, song, choice, text, source):
        """Keep the result of a search.

        Returns:
            Whether nothing was found and there were other lyrics, which stay.
        """
        key = self._song_key(song)
        self.refresh.discard(key)
        found = self._found_for(song)
        if text:
            previous = found and found["previous"]
            if found and found["current"]["text"] != text:
                previous = found["current"]
            self._save_found(song, {
                "current": {
                    "text": text, "source": source or "", "choice": choice},
                "previous": previous})
            return False
        if not found:
            self.missing.add((key, choice_id(choice)))
            return False
        try:
            store.save_choice(song, found["current"]["choice"])
        except STORE_ERRORS:
            logger.warning("The choice could not be undone", exc_info=True)
        return True

    def _show(self):
        """Parse the lyrics, and adapt them if the user wants it."""
        original = self.original = self.lyrics = parse(self.text)
        self.mode_error = ""
        key = self._mode_key()
        if key in self.adapted:
            self.lyrics = Lyrics(self.adapted[key], original.times)
        elif key:
            self._adapt(key)
        self.changed.emit()
        self.line = -1
        self.line_changed.emit(-1)
        if self.active and original.times:
            self.line_timer.start()
        else:
            self.line_timer.stop()
        self._update_line()

    def _mode_key(self):
        """Return what identifies the lyrics to adapt, or None."""
        if not self.active or not self.original.text:
            return None
        lines = tuple(self.original.lines)
        if self.mode == TRANSLATE:
            return TRANSLATE, self.target_language, lines
        if self.mode == ROMANIZE and self.can_romanize:
            return ROMANIZE, "", lines
        return None

    def _adapt(self, key):
        """Translate or romanize the lyrics in another thread."""
        if key in self.adapting:
            return
        self.adapting.add(key)
        mode, target, lines = key

        def on_texts(texts, error):
            self.adapting.discard(key)
            if not error:
                self.adapted[key] = texts
                if len(self.adapted) > MAX_ANSWERS:
                    del self.adapted[next(iter(self.adapted))]
            if key != self._mode_key():
                return
            if not error:
                self.lyrics = Lyrics(texts, self.original.times)
            elif mode == TRANSLATE:
                self.mode_error = i18nc(
                    "@info", "The lyrics could not be translated: %1", error)
            else:
                self.mode_error = i18nc(
                    "@info", "The lyrics could not be romanized: %1", error)
            self.changed.emit()

        self.tasks.run(
            (lambda: _translate(lines, target))
            if mode == TRANSLATE else (lambda: _romanize(lines)), on_texts)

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

"""What the user has decided about each song, which is kept in LMDB databases.

There are two databases: the lyrics, and the songs of the online services that
the user has chosen because they have another name there. That of the lyrics
has those that the user has written and those found online for each song, with
the ones that they replaced. A third one has the translations, so each one is
only requested once; its keys are digests of the language and the original
lines.

Each key of the others is the SHA-256 digest of the title, the artists and the
album of a song, because LMDB does not accept long keys. Each value is a JSON
object with those fields and "lyrics", "found" or both, or "choice", encoded in
UTF-8.
"""

import hashlib
import json
import os
import unicodedata

from ..constants import APP_NAME, ORGANIZATION
from . import lmdb_database

DATA_HOME = (
    os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
)
DATA_DIR = os.path.join(DATA_HOME, ORGANIZATION, APP_NAME)
LYRICS_DIR = os.path.join(DATA_DIR, "lyrics")
CHOICES_DIR = os.path.join(DATA_DIR, "choices")
TRANSLATIONS_DIR = os.path.join(DATA_DIR, "translations")
SONG_FIELDS = ("title", "artists", "album")


def song_key(song):
    """Key of a song, which does not depend on the case of its name."""
    names = [
        unicodedata.normalize("NFKC", song.get(field) or "").casefold().strip()
        for field in SONG_FIELDS
    ]
    return hashlib.sha256("\n".join(names).encode()).hexdigest().encode()


def _load(song, field, database_dir):
    """Value saved for a song, or None if there is none."""
    if not os.path.exists(os.path.join(database_dir, "data.mdb")):
        return None
    with lmdb_database.Database(
        database_dir, lmdb_database.READ_ONLY
    ) as database:
        content = database.get(song_key(song))
    return json.loads(content).get(field) if content else None


def _save(song, field, value, database_dir):
    """Save a value for a song, or remove it if it is None.

    The other values that the database has for the song are kept.
    """
    os.makedirs(database_dir, mode=0o700, exist_ok=True)
    key = song_key(song)
    with lmdb_database.Database(database_dir) as database:
        content = json.loads(database.get(key) or b"{}")
        content.pop(field, None)
        if value is not None:
            content[field] = value
        if content.keys() <= set(SONG_FIELDS):
            database.delete(key)
            return
        content |= {name: song.get(name) or "" for name in SONG_FIELDS}
        database.put(key, json.dumps(content, ensure_ascii=False).encode())


def load_lyrics(song, database_dir=LYRICS_DIR):
    """Lyrics saved for a song, or None if there are none."""
    return _load(song, "lyrics", database_dir)


def save_lyrics(song, lyrics, database_dir=LYRICS_DIR):
    """Save the lyrics of a song, or remove them if they are empty."""
    _save(song, "lyrics", lyrics if lyrics.strip() else None, database_dir)


def load_choice(song, database_dir=CHOICES_DIR):
    """Song of an online service chosen for a song, or None.

    It is one of the results of online_search.search_songs().
    """
    return _load(song, "choice", database_dir)


def save_choice(song, choice, database_dir=CHOICES_DIR):
    """Save the song chosen for another one, or remove it if it is None."""
    _save(song, "choice", choice, database_dir)


def load_found(song, database_dir=LYRICS_DIR):
    """Lyrics found online for a song, or None.

    It is a dictionary with "current" and "previous", which may be None. Each
    one has "text", "source" and "choice", as in save_choice().
    """
    return _load(song, "found", database_dir)


def save_found(song, found, database_dir=LYRICS_DIR):
    """Save the lyrics found online for a song."""
    _save(song, "found", found, database_dir)


def _translation_key(lines, language):
    content = json.dumps([language, *lines]).encode()
    return hashlib.sha256(content).hexdigest().encode()


def load_translation(lines, language, database_dir=TRANSLATIONS_DIR):
    """Translation saved for some lines, or None if there is none."""
    if not os.path.exists(os.path.join(database_dir, "data.mdb")):
        return None
    with lmdb_database.Database(
        database_dir, lmdb_database.READ_ONLY
    ) as database:
        content = database.get(_translation_key(lines, language))
    return json.loads(content) if content else None


def save_translation(lines, language, texts, database_dir=TRANSLATIONS_DIR):
    """Save the translation of some lines."""
    os.makedirs(database_dir, mode=0o700, exist_ok=True)
    with lmdb_database.Database(database_dir) as database:
        database.put(
            _translation_key(lines, language),
            json.dumps(texts, ensure_ascii=False).encode(),
        )

"""Helpers for the files, the settings and the data of the songs."""

import re
import unicodedata

from PySide6.QtCore import QIODevice, QSaveFile

from .constants import (
    ALBUM_TYPES,
    CACHE_SETTING,
    DEFAULT_CACHE_SIZE,
    MAX_CACHE_SIZE,
    MIN_CACHE_SIZE,
)
from .discs import shown_disc
from .i18n import i18nc


def write_file(path, text):
    """Write a whole file, or leave the previous one if something fails.

    Returns:
        The description of the error, or "" if there is none.
    """
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        return str(error)
    file = QSaveFile(str(path))
    if (file.open(QIODevice.OpenModeFlag.WriteOnly)
            and file.write(text.encode()) >= 0 and file.commit()):
        return ""
    return file.errorString()


def read_cache_size(settings):
    """Return the MB of disk that the user gives to the web player."""
    size = settings.value(CACHE_SETTING, DEFAULT_CACHE_SIZE, int)
    return min(max(size, MIN_CACHE_SIZE), MAX_CACHE_SIZE)


def format_time(seconds):
    """Return seconds as m:ss or h:mm:ss."""
    minutes, seconds = divmod(int(seconds or 0), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}:{minutes:02}:{seconds:02}"
    return f"{minutes}:{seconds:02}"


def artwork_url(template, size):
    """Return the address of an artwork at the given size in pixels."""
    url = re.sub(r"\{w\}|\{h\}", str(size), template or "")
    return url.replace("{c}", "bb").replace("{f}", "jpg")


def join_details(item):
    """Return the artist, album and year of an item in one line."""
    # The songs of older histories have no date.
    year = item.get("released", "")[:4] if item["type"] in ALBUM_TYPES else ""
    return " · ".join(
        text for text in (item["artist"], item["album"], year) if text)


def song_numbers(item):
    """Return the track of a song, with two digits, and its disc.

    The disc is left out if the album has only one. The songs of older
    histories have neither of them.
    """
    disc, track = shown_disc(item), item.get("track")
    return " · ".join(filter(None, (
        i18nc("@info number", "Disc %1", disc) if disc else "",
        i18nc("@info number", "Track %1", f"{track:02}") if track else "")))


def remove_accents(text):
    """Return a text without accents, with its characters decomposed."""
    return "".join(char for char in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(char))

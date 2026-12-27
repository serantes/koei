"""Helpers to format the data of the songs."""

import re
import unicodedata

from PySide6.QtCore import QIODevice, QSaveFile

from .constants import ALBUM_TYPES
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


def matches(term, text):
    """Return whether a text has every word, ignoring case and accents.

    The signs between words, such as "&", are ignored too, because the names
    of several artists can be joined in other ways.
    """
    term, text = (remove_accents(value).casefold() for value in (term, text))
    names = [word.strip(",;") for word in term.split()
             if any(map(str.isalnum, word))]
    return all(word in text for word in names or term.split())


def matches_title(term, item):
    """Return whether a search is for this album.

    The words are in the title, or shared between the title and the artist.
    Those that only name the artist do not find all of their albums, which
    have their own type of search.
    """
    title, artist = item["title"], item["artist"]
    return matches(term, title) or (
        matches(term, f"{title} {artist}") and not matches(term, artist))


def matches_song(term, item):
    """Return whether the title and the artist of a song have every word."""
    return matches(term, f"{item['title']} {item['artist']}")


def matches_artist(term, item):
    """Return whether the artist of an item has every word."""
    return matches(term, item["artist"])

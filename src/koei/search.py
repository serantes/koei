"""Searches: which of the results of Apple Music are shown.

Apple looks for the words in all the fields, and it also finds other
spellings, so its results are more than what the user asks for.
"""

import re
from difflib import get_close_matches

from .constants import ALBUM_TYPES, HEADER_TYPE
from .fetch import PAGE_LIMIT, content_path, fetch_all, newest_first
from .i18n import i18nc
from .utils import remove_accents

CATALOG_SEARCH = "/v1/catalog/{storefront}/search"
LIBRARY_SEARCH = "/v1/me/library/search"
# Types of search that are not one of the types of Apple.
EVERYTHING, ALBUM_ARTIST = "all", "albumartist"
# Those of Apple.
TYPES = ("artists", "albums", "songs", "playlists")
# Apple also finds the words in other fields, so these results are filtered.
FILTERED_TYPES = ("songs", "albums", ALBUM_ARTIST)
# The most that Apple gives in one request.
SEARCH_LIMIT = 25
# Results of each type that are shown when they are all searched for.
GROUP_SIZE = 5
# Albums of an artist that are sorted. Some composers have thousands of them.
MAX_ALBUMS = 300

# Letters that Unicode does not take apart, and a sign that is used as one.
_LETTERS = str.maketrans({
    "ø": "o", "đ": "d", "ð": "d", "ł": "l", "ı": "i", "þ": "th", "æ": "ae",
    "œ": "oe", "$": "s"})
# Signs that do not separate words, as in "Don't" and "R.E.M."
_INNER_SIGNS = re.compile(r"['’‘`´.]")
# The one of "P!nk".
_INNER_MARK = re.compile(r"(?<=\w)!(?=\w)")
# How alike two spellings of a word are, and letters that it needs to compare
# them, since many short words are alike.
_CLOSENESS = 0.85
_MIN_LETTERS = 5
# Words that join names. They can also be a sign, or not be there.
_JOINERS = {"and", "y", "e", "et", "und", "n", "feat", "ft", "featuring",
            "with", "con"}


def split_words(text):
    """Return the words of a text, without what people write in other ways."""
    text = remove_accents(_INNER_SIGNS.sub("", text.casefold()))
    return re.findall(
        r"\w+", _INNER_MARK.sub("i", text.translate(_LETTERS)))


def _wanted_words(term):
    """Return the words that a result of a search needs."""
    words = split_words(term)
    return [word for word in words if word not in _JOINERS] or words


def _has_word(names, word):
    """Return whether a text has a word, also if it is split, as "AC/DC"."""
    return any(
        word in name or (word.startswith(name)
                         and "".join(names[place:]).startswith(word))
        for place, name in enumerate(names))


def matches(term, *texts):
    """Return whether each word of a search is in one of some texts.

    Case, accents, signs and the words that join names are ignored.
    """
    words = _wanted_words(term)
    if not words:  # There are only signs, as in the name of the band "!!!".
        return any(term in text for text in texts)
    names = [split_words(text) for text in texts]
    return all(any(_has_word(name, word) for name in names) for word in words)


def _is_written_otherwise(word, names, title):
    """Return whether a word has another spelling, or the title other script.

    Args:
        word: Word of a search that is not in an item.
        names: Words of the item.
        title: Words of its title.
    """
    if len(word) >= _MIN_LETTERS and get_close_matches(
            word, names, 1, _CLOSENESS):
        return True
    return bool(title) and all(
        name.isascii() != word.isascii() for name in title)


def is_artist(term, name):
    """Return whether the artist that Apple finds is that of a search.

    With another name of the artist, none of the words is in it. If only some
    of them are, the search is not just for that artist.
    """
    words, names = _wanted_words(term), split_words(name)
    missing = [word for word in words if not _has_word(names, word)]
    return missing == words or all(
        _is_written_otherwise(word, names, names) for word in missing)


class SearchFilter:
    """Tells which results of a search are what the user asks for.

    - Songs: the words are in the title or in their artists and composers.
    - Albums: the words are in the title, or shared between the title and the
      artist. Those that only name the artist do not find all of their albums,
      which have their own type of search.
    - Albums of an artist: the words are in the artist.
    - Songs and albums, if everything is searched for: the words are in any
      of those places.
    """

    def __init__(self, kind, term):
        self.kind = kind
        self.term = term

    def __call__(self, item):
        """Return whether to show an item."""
        title, artist = item["title"], item["artist"]
        if self.kind == ALBUM_ARTIST:
            return matches(self.term, artist)
        if self.kind == "albums":
            return matches(self.term, title) or (
                matches(self.term, title, artist)
                and not matches(self.term, artist))
        return matches(self.term, title, artist, *self._credits(item))

    def is_variant(self, item):
        """Return whether an item has the words, but written in another way.

        Apple corrects the spelling, and it also finds the titles that are in
        their own script by how they sound.
        """
        fields = [split_words(text) for text in (
            item["title"], item["artist"], item["album"],
            *self._credits(item))]
        missing = [word for word in _wanted_words(self.term)
                   if not any(_has_word(names, word) for names in fields)]
        every_name = [name for names in fields for name in names]
        return bool(missing) and all(
            _is_written_otherwise(word, every_name, fields[0])
            for word in missing)

    @staticmethod
    def _credits(item):
        return item.get("albumArtist", ""), item.get("composer", "")


def type_label(kind):
    """Return the name of a type of items."""
    return {
        "artists": i18nc("@item:inlistbox", "Artists"),
        "albums": i18nc("@item:inlistbox", "Albums"),
        "songs": i18nc("@item:inlistbox", "Songs"),
        "playlists": i18nc("@item:inlistbox", "Playlists")}[kind]


def header(kind, has_more):
    """Return the row that goes before the results of a type.

    Args:
        kind: Name of the type.
        has_more: Whether there are more results than those of the group.
    """
    return {
        "id": kind, "type": HEADER_TYPE, "title": type_label(kind),
        "artist": "", "album": "", "duration": 0, "artwork": "", "href": "",
        "playable": False, "hasMore": has_more}


def in_groups(term, items):
    """Return the best results of each type, after the row of the type.

    Args:
        term: What the user has written.
        items: Results of Apple, whose types go from the most relevant one.
    """
    groups = {}
    for item in items:
        groups.setdefault(
            item["type"].removeprefix("library-"), []).append(item)
    rows = []
    for kind, group in groups.items():
        if kind not in TYPES:
            continue
        best = group
        if kind in FILTERED_TYPES:
            best = _wanted(SearchFilter(EVERYTHING, term), group)
        rows += [
            header(kind, len(best) > GROUP_SIZE or len(group) >= SEARCH_LIMIT),
            *best[:GROUP_SIZE]]
    return rows


def _wanted(accept, items):
    """Return the results that pass a filter, or all of them if none does."""
    accepted = [*filter(accept, items)]
    if accepted and items[0] is not accepted[0] and (
            accept.is_variant(items[0])):
        accepted.insert(0, items[0])
    return accepted or items


def find_artist_albums(backend, term, callback):
    """Find the albums of the artist to whom a search refers.

    Args:
        backend: Where the requests are made.
        term: What the user has written.
        callback: Function that receives the albums, the newest first. There
            are none if Apple does not find the artist, or does not answer.
    """
    def on_artists(reply):
        artist = next(iter(reply.get("items", [])), None)
        if artist and artist["href"] and is_artist(term, artist["title"]):
            fetch_all(backend, content_path(artist), {"limit": PAGE_LIMIT},
                      on_albums, MAX_ALBUMS)
        else:
            callback([])

    def on_albums(items, error):
        albums = [item for item in items if item["type"] in ALBUM_TYPES]
        if error:
            callback([])
        elif len(items) < MAX_ALBUMS:
            callback(newest_first(albums))
        else:
            callback(albums)  # The most popular ones, as Apple sorts them.

    backend.request(
        CATALOG_SEARCH, {"term": term, "types": "artists", "limit": 1},
        on_artists)

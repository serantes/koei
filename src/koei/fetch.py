"""Requests of the contents of artists, albums and playlists."""

from urllib.parse import parse_qsl, urlsplit

from .constants import ALBUM_TYPES, ARTIST_TYPES, SONG_TYPES

PAGE_LIMIT = 100
# Albums whose songs are requested at the same time.
MAX_REQUESTS = 8


def following_request(reply, params):
    """Return the path and parameters of the next page, or None."""
    if not reply["next"]:
        return None
    parts = urlsplit(reply["next"])
    return parts.path, {**params, **dict(parse_qsl(parts.query))}


def fetch_all(backend, path, params, callback):
    """Request every page; callback receives the items and an error or ''."""
    items = []

    def on_reply(params, reply):
        if "error" in reply:
            callback(items, reply["error"] or "?")
            return
        items.extend(reply["items"])
        request = following_request(reply, params)
        if request:
            ask(*request)
        else:
            callback(items, "")

    def ask(path, params):
        backend.request(path, params, lambda reply: on_reply(params, reply))

    ask(path, params)


def content_path(item):
    """Return the path of the albums of an artist or the songs of the rest."""
    content = "albums" if item["type"] in ARTIST_TYPES else "tracks"
    return f"{urlsplit(item['href']).path}/{content}"


def oldest_first(albums):
    """Return the albums by date, with the undated ones at the end."""
    return sorted(
        albums, key=lambda album: (not album["released"], album["released"]))


def newest_first(albums):
    """Return the albums by date, with the undated ones at the end."""
    return sorted(
        albums, key=lambda album: (bool(album["released"]),
                                   album["released"]), reverse=True)


def by_track(songs):
    """Return the songs of an album by disc and track."""
    return sorted(songs, key=lambda song: (song["disc"], song["track"]))


def content_order(item):
    """Return the function that sorts the contents of an item, or None."""
    if item["type"] in ARTIST_TYPES:
        return newest_first
    if item["type"] in ALBUM_TYPES:
        return by_track
    return None  # The order of a playlist is its own.


def collect_songs(backend, item, callback, newest=False):
    """Find the songs of an item, in the order in which they are queued.

    Args:
        backend: Where the requests are made.
        item: Song, album, artist or playlist.
        callback: Function that receives the songs that can be played and the
            list of errors.
        newest: Whether the albums of an artist go from the newest to the
            oldest, instead of from the oldest to the newest.
    """
    if item["type"] in SONG_TYPES:
        callback([item], [])
        return
    params = {"limit": PAGE_LIMIT}
    if item["type"] not in ARTIST_TYPES:
        _collect_from([item], backend, params, callback)
        return

    def on_albums(albums, error):
        if error:
            callback([], [error])
        else:
            arrange = newest_first if newest else oldest_first
            _collect_from(arrange(albums), backend, params, callback)

    fetch_all(backend, content_path(item), params, on_albums)


def _collect_from(sources, backend, params, callback):
    """Join the songs of several albums, or of a playlist, in order."""
    sources = [source for source in sources if source["href"]]
    if not sources:
        callback([], [])
        return
    found = {}
    errors = []
    waiting = iter(enumerate(sources))

    def ask():
        number, source = next(waiting, (None, None))
        if source is None:
            return
        fetch_all(backend, content_path(source), params,
                  lambda songs, error: on_songs(number, songs, error))

    def on_songs(number, songs, error):
        if error:
            errors.append(error)
        order = content_order(sources[number])
        found[number] = order(songs) if order else songs
        if len(found) < len(sources):
            ask()
            return
        callback([song for number in range(len(sources))
                  for song in found[number]
                  if song["type"] in SONG_TYPES and song["playable"]], errors)

    for _request in range(MAX_REQUESTS):
        ask()

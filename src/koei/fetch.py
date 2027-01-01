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


def fetch_all(backend, path, params, callback, limit=None):
    """Request every page; callback receives the items and an error or ''.

    With a limit, no more pages are requested once there are that many items.
    """
    items = []

    def on_reply(params, reply):
        if "error" in reply:
            callback(items, reply["error"] or "?")
            return
        items.extend(reply["items"])
        request = following_request(reply, params)
        if request and (limit is None or len(items) < limit):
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


def collect_songs(backend, items, callback, newest=False):
    """Find the songs of some items, in the order in which they are queued.

    Args:
        backend: Where the requests are made.
        items: Songs, albums, artists and playlists.
        callback: Function that receives the songs that can be played and the
            list of errors.
        newest: Whether the albums of an artist go from the newest to the
            oldest, instead of from the oldest to the newest.
    """
    params = {"limit": PAGE_LIMIT}
    arrange = newest_first if newest else oldest_first
    errors = []

    def on_albums(albums):
        sources = []
        for item in items:
            sources += (arrange(albums[item["id"]])
                        if item["type"] in ARTIST_TYPES else [item])
        _fetch_each(
            backend, [source for source in sources
                      if source["type"] not in SONG_TYPES],
            params, errors, lambda songs: on_songs(sources, songs))

    def on_songs(sources, contents):
        songs = []
        for source in sources:
            if source["type"] in SONG_TYPES:
                songs.append(source)
                continue
            order = content_order(source)
            found = contents[source["id"]]
            songs += order(found) if order else found
        callback([song for song in songs
                  if song["type"] in SONG_TYPES and song["playable"]], errors)

    _fetch_each(
        backend, [item for item in items if item["type"] in ARTIST_TYPES],
        params, errors, on_albums)


def _fetch_each(backend, items, params, errors, callback):
    """Request the contents of several items, some of them at the same time.

    Args:
        backend: Where the requests are made.
        items: Items whose contents are requested.
        params: Parameters of the requests.
        errors: List to which those of the requests are added.
        callback: Function that receives the contents of each item, by its
            identifier.
    """
    found = {item["id"]: [] for item in items}
    paths = {item["id"]: content_path(item) for item in items if item["href"]}
    if not paths:
        callback(found)
        return
    waiting = iter(list(paths.items()))
    missing = set(paths)

    def ask():
        item_id, path = next(waiting, (None, None))
        if path:
            fetch_all(backend, path, params,
                      lambda contents, error: on_contents(
                          item_id, contents, error))

    def on_contents(item_id, contents, error):
        if error:
            errors.append(error)
        found[item_id] = contents
        missing.discard(item_id)
        if missing:
            ask()
        else:
            callback(found)

    for _request in range(MAX_REQUESTS):
        ask()

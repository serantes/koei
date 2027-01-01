"""Requests of the contents of artists, albums and playlists."""

from urllib.parse import parse_qsl, urlsplit

from .constants import ALBUM_TYPES, ARTIST_TYPES, SONG_TYPES

PAGE_LIMIT = 100
# Albums whose songs are requested at the same time.
MAX_REQUESTS = 8
# Albums of an artist that are sorted, and whose songs are added to the queue.
# Some composers have thousands of them.
MAX_ALBUMS = 300
# Albums that are requested with their songs at once. Apple needs some seconds
# to put a hundred of them together.
FULL_ALBUMS = 50


def following_request(reply, params):
    """Return the path and parameters of the next page, or None."""
    if not reply["next"]:
        return None
    parts = urlsplit(reply["next"])
    return parts.path, {**params, **dict(parse_qsl(parts.query))}


def fetch_all(backend, path, params, callback, limit=None):
    """Request every page of a list.

    Args:
        backend: Where the requests are made.
        path: Path of the first page.
        params: Parameters of the requests.
        callback: Function that receives the items, an error or "", and the
            path and parameters of the page that follows, or None if there
            are no more.
        limit: Number of items with which no more pages are requested, or
            None.
    """
    items = []

    def on_reply(params, reply):
        if "error" in reply:
            callback(items, reply["error"] or "?", None)
            return
        items.extend(reply["items"])
        request = following_request(reply, params)
        if request and (limit is None or len(items) < limit):
            ask(*request)
        else:
            callback(items, "", request)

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
        callback: Function that receives the songs that can be played, the
            list of errors, and whether some artist has more albums than
            those from which the songs are, which are the most popular ones.
        newest: Whether the albums of an artist go from the newest to the
            oldest, instead of from the oldest to the newest.
    """
    arrange = newest_first if newest else oldest_first
    errors = []

    def on_albums(albums, is_cut):
        sources = []
        for item in items:
            sources += (arrange(albums[item["id"]])
                        if item["type"] in ARTIST_TYPES else [item])
        _fetch_each(
            backend, [source for source in sources
                      if source["type"] not in SONG_TYPES
                      and "tracks" not in source],
            errors, lambda songs, _is_cut: on_songs(sources, songs, is_cut))

    def on_songs(sources, contents, is_cut):
        songs = []
        for source in sources:
            if source["type"] in SONG_TYPES:
                songs.append(source)
                continue
            order = content_order(source)
            found = source.get("tracks") or contents.get(source["id"], [])
            songs += order(found) if order else found
        callback([song for song in songs
                  if song["type"] in SONG_TYPES and song["playable"]],
                 errors, is_cut)

    _fetch_each(
        backend, [item for item in items if item["type"] in ARTIST_TYPES],
        errors, on_albums)


def _content_options(item):
    """Return the parameters to ask for the contents of an item, and a limit.

    The albums of the catalog can come with their songs. Otherwise, each one
    needs another request, and Apple refuses them when there are too many.
    """
    if item["type"] == "artists":
        return {"limit": FULL_ALBUMS, "include": "tracks"}, MAX_ALBUMS
    return {"limit": PAGE_LIMIT}, None


def _fetch_each(backend, items, errors, callback):
    """Request the contents of several items, some of them at the same time.

    Args:
        backend: Where the requests are made.
        items: Items whose contents are requested.
        errors: List to which those of the requests are added.
        callback: Function that receives the contents of each item, by its
            identifier, and whether some of them have more.
    """
    found = {item["id"]: [] for item in items}
    asked = {item["id"]: item for item in items if item["href"]}
    if not asked:
        callback(found, False)
        return
    waiting = iter(list(asked.values()))
    missing = set(asked)
    cut = set()

    def ask():
        item = next(waiting, None)
        if item:
            params, limit = _content_options(item)
            fetch_all(backend, content_path(item), params,
                      lambda *result: on_contents(item["id"], *result), limit)

    def on_contents(item_id, contents, error, rest):
        if error:
            errors.append(error)
        if rest:
            cut.add(item_id)
        found[item_id] = contents
        missing.discard(item_id)
        if missing:
            ask()
        else:
            callback(found, bool(cut))

    for _request in range(MAX_REQUESTS):
        ask()

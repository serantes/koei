"""Tests of the search of the songs of artists, albums and playlists."""

from conftest import make_item

from koei import fetch
from koei.fetch import collect_songs


def make_album(number, released=""):
    """Return an album with an address."""
    return make_item(number, type="albums", released=released,
                     href=f"/v1/catalog/es/albums/{number}")


def make_artist(**changes):
    """Return an artist of the catalog."""
    return make_item(1, type="artists", href="/v1/catalog/es/artists/1",
                     **changes)


def collect(backend, *items, newest=False):
    """Start a search and return the list where its result will be."""
    results = []
    collect_songs(
        backend, items, lambda *result: results.append(result), newest)
    return results


def ids(songs):
    """Return the identifiers of some songs."""
    return [song["id"] for song in songs]


def test_song(backend):
    """A song needs no request."""
    song = make_item(1)
    assert collect(backend, song) == [([song], [], False)]
    assert not backend.requests


def test_album(backend):
    """The songs of every page are sorted; what is not a song is left out."""
    results = collect(backend, make_album(1))
    backend.reply([make_item(1, disc=2), make_item(2, disc=1)], "/next?o=2")
    assert not results
    backend.reply([
        make_item(3, disc=1, track=1), make_item(4, type="music-videos"),
        make_item(5, playable=False)])
    songs, errors, is_cut = results[0]
    assert ids(songs) == ["i.3", "i.2", "i.1"] and not errors and not is_cut


def test_playlist_keeps_its_order(backend):
    """The songs of a playlist are not sorted."""
    results = collect(
        backend, make_item(1, type="playlists", href="/v1/x/playlists/1"))
    backend.reply([make_item(2), make_item(1)])
    assert ids(results[0][0]) == ["i.2", "i.1"]


def test_artist(monkeypatch, backend):
    """Albums go from the oldest, whatever the order of the replies."""
    monkeypatch.setattr(fetch, "MAX_REQUESTS", 4)
    results = collect(backend, make_artist())
    backend.reply([
        make_album(1), make_album(2, "2016-05-08"), make_album(3, "2016"),
        make_album(4, "1993"), make_album(5, "2020")])
    assert len(backend.requests) == 1 + 4
    while 1 < len(backend.requests):
        # The newest request is answered first.
        path, _params, reply = backend.requests.pop()
        number = int(path.split("/")[-2])
        if number == 3:
            reply({"error": "Not found"})
        else:
            reply({"items": [
                make_item(number * 10 + 1, track=2),
                make_item(number * 10, track=1)], "next": ""})
    songs, errors, is_cut = results[0]
    assert ids(songs) == ["i.40", "i.41", "i.20", "i.21", "i.50", "i.51",
                          "i.10", "i.11"]
    assert errors == ["Not found"] and not is_cut


def test_albums_with_their_songs(backend):
    """Only the songs of the albums that come without them are requested."""
    results = collect(backend, make_artist())
    assert [request[:2] for request in backend.requests] == [(
        "/v1/catalog/es/artists/1/albums",
        {"limit": 50, "include": "tracks"})]
    full = {**make_album(1, "2003"), "tracks": [
        make_item(11, disc=2), make_item(12, disc=1),
        make_item(13, playable=False)]}
    backend.reply([full, {**make_album(3, "2001"), "tracks": []}])
    assert results == [([full["tracks"][1], full["tracks"][0]], [], False)]
    assert len(backend.requests) == 1
    results = collect(backend, make_artist())
    backend.reply([full, make_album(2, "2002")])
    assert [path for path, *_rest in backend.requests[2:]] == [
        "/v1/catalog/es/albums/2/tracks"]
    backend.reply([make_item(21)])
    assert ids(results[0][0]) == ["i.21", "i.12", "i.11"]


def test_artist_with_thousands_of_albums(backend):
    """Only the songs of the most popular ones are found, and it is told."""
    results = collect(backend, make_artist(), make_item(1000))
    for start in range(0, 300, 50):
        assert not results
        backend.reply(
            [{**make_album(number, f"{2000 - number}"),
              "tracks": [make_item(number)]}
             for number in range(start, start + 50)],
            f"/v1/catalog/es/artists/1/albums?offset={start + 50}")
    assert len(backend.requests) == 6
    songs, errors, is_cut = results[0]
    assert ids(songs) == [
        *(f"i.{number}" for number in reversed(range(300))), "i.1000"]
    assert not errors and is_cut


def test_artist_of_the_library(backend):
    """The albums are those of the user, so there is no limit."""
    results = collect(backend, make_item(
        1, type="library-artists", href="/v1/me/library/artists/r.1"))
    path, params, _reply = backend.requests[0]
    assert (path, params) == (
        "/v1/me/library/artists/r.1/albums", {"limit": 100})
    backend.reply([{**make_album(number), "tracks": []}
                   for number in range(300)], f"{path}?offset=300")
    assert backend.requests[-1][1] == {"limit": 100, "offset": "300"}
    backend.reply([{**make_album(300), "tracks": [make_item(1)]}])
    assert ids(results[0][0]) == ["i.1"] and not results[0][2]


def test_artist_newest_first(backend):
    """Albums go from the newest, but their songs keep their order."""
    results = collect(backend, make_artist(), newest=True)
    backend.reply([
        make_album(1), make_album(2, "1993"), make_album(3, "2020")])
    for path, _params, reply in backend.requests[1:]:
        number = int(path.split("/")[-2])
        reply({"items": [
            make_item(number * 10 + 1, track=2),
            make_item(number * 10, track=1)], "next": ""})
    assert ids(results[0][0]) == ["i.30", "i.31", "i.20", "i.21", "i.10",
                                  "i.11"]


def test_several_items(backend):
    """Their songs are in the order of the items, also if one fails."""
    song, other = make_item(1), make_item(2)
    artist, playlist = (
        make_item(number, type=kind, href=f"/v1/x/{kind}/{number}")
        for number, kind in ((3, "artists"), (4, "playlists")))
    results = collect(
        backend, song, artist, make_album(5), other, playlist, make_album(6))
    assert [path for path, *_rest in backend.requests] == [
        "/v1/x/artists/3/albums"]
    backend.reply([make_album(8, "2001"), make_album(7, "1999")])
    requests = {path.split("/")[-2]: reply
                for path, _params, reply in backend.requests[1:]}
    assert list(requests) == ["7", "8", "5", "4", "6"]
    for number in ("4", "5", "7", "8"):
        requests[number]({
            "items": [make_item(int(number) * 10)], "next": ""})
    assert not results
    requests["6"]({"error": "Timeout"})
    songs, errors, is_cut = results[0]
    assert ids(songs) == ["i.1", "i.70", "i.80", "i.50", "i.2", "i.40"]
    assert errors == ["Timeout"]


def test_item_without_address(backend):
    """It has no songs, and it does not stop the others."""
    results = collect(backend, make_item(1, type="albums"), make_item(2))
    assert ids(results[0][0]) == ["i.2"]


def test_artist_error(backend):
    """Without the albums there are no songs."""
    results = collect(
        backend, make_item(1, type="artists", href="/v1/x/artists/1"))
    backend.requests[-1][2]({"error": "Timeout"})
    assert results == [([], ["Timeout"], False)]

"""Tests of the search of the songs of artists, albums and playlists."""

from conftest import make_item

from koei import fetch
from koei.fetch import collect_songs


def make_album(number, released=""):
    """Return an album with an address."""
    return make_item(number, type="albums", released=released,
                     href=f"/v1/catalog/es/albums/{number}")


def collect(backend, item, newest=False):
    """Start a search and return the list where its result will be."""
    results = []
    collect_songs(
        backend, item, lambda *result: results.append(result), newest)
    return results


def ids(songs):
    """Return the identifiers of some songs."""
    return [song["id"] for song in songs]


def test_song(backend):
    """A song needs no request."""
    song = make_item(1)
    assert collect(backend, song) == [([song], [])]
    assert not backend.requests


def test_album(backend):
    """The songs of every page are sorted; what is not a song is left out."""
    results = collect(backend, make_album(1))
    backend.reply([make_item(1, disc=2), make_item(2, disc=1)], "/next?o=2")
    assert not results
    backend.reply([
        make_item(3, disc=1, track=1), make_item(4, type="music-videos"),
        make_item(5, playable=False)])
    songs, errors = results[0]
    assert ids(songs) == ["i.3", "i.2", "i.1"] and not errors


def test_playlist_keeps_its_order(backend):
    """The songs of a playlist are not sorted."""
    results = collect(
        backend, make_item(1, type="playlists", href="/v1/x/playlists/1"))
    backend.reply([make_item(2), make_item(1)])
    assert ids(results[0][0]) == ["i.2", "i.1"]


def test_artist(monkeypatch, backend):
    """Albums go from the oldest, whatever the order of the replies."""
    monkeypatch.setattr(fetch, "MAX_REQUESTS", 4)
    results = collect(backend, make_item(
        1, type="artists", href="/v1/catalog/es/artists/1"))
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
    songs, errors = results[0]
    assert ids(songs) == ["i.40", "i.41", "i.20", "i.21", "i.50", "i.51",
                          "i.10", "i.11"]
    assert errors == ["Not found"]


def test_artist_newest_first(backend):
    """Albums go from the newest, but their songs keep their order."""
    results = collect(backend, make_item(
        1, type="artists", href="/v1/catalog/es/artists/1"), newest=True)
    backend.reply([
        make_album(1), make_album(2, "1993"), make_album(3, "2020")])
    for path, _params, reply in backend.requests[1:]:
        number = int(path.split("/")[-2])
        reply({"items": [
            make_item(number * 10 + 1, track=2),
            make_item(number * 10, track=1)], "next": ""})
    assert ids(results[0][0]) == ["i.30", "i.31", "i.20", "i.21", "i.10",
                                  "i.11"]


def test_artist_error(backend):
    """Without the albums there are no songs."""
    results = collect(
        backend, make_item(1, type="artists", href="/v1/x/artists/1"))
    backend.requests[-1][2]({"error": "Timeout"})
    assert results == [([], ["Timeout"])]

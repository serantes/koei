"""Tests of the download of the artwork, from a server of their own."""

import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from conftest import make_item
from PySide6.QtCore import QBuffer, QUrl
from PySide6.QtGui import QImage
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest

from koei import artwork
from koei.artwork import LIBRARY_SONGS, ArtworkLoader


def make_picture():
    """Return the bytes of a small picture."""
    image = QImage(8, 8, QImage.Format.Format_RGB32)
    image.fill(0x336699)
    buffer = QBuffer()
    buffer.open(QBuffer.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return buffer.data().data()


class Handler(BaseHTTPRequestHandler):
    """Gives a picture, or the failure that the server has for the path."""

    def do_GET(self):
        """Answer a request."""
        server = self.server
        server.requests[self.path] += 1
        # "cut" is an answer without its end.
        failure = server.failures.get(self.path)
        self.send_response(failure if isinstance(failure, int) else 200)
        length = len(server.picture) * (2 if failure == "cut" else 1)
        self.send_header("Content-Length", str(length))
        self.end_headers()
        self.wfile.write(server.picture)

    def log_message(self, *_args):
        """Do not write the requests."""


@pytest.fixture
def server(qapp):
    """Return a server of pictures."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.picture = make_picture()
    server.requests = Counter()
    server.failures = {}
    server.url = f"http://127.0.0.1:{server.server_port}"
    thread = threading.Thread(
        target=server.serve_forever, args=(0.01,), daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()
    thread.join()


@pytest.fixture(autouse=True)
def quick(monkeypatch, tmp_path):
    """Make the waits short, and do not share the pictures of the disk."""
    monkeypatch.setattr(artwork, "RETRY_MS", 50)
    monkeypatch.setattr(artwork, "GATHER_MS", 50)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))


def uploaded(server, number, signature):
    """Return an uploaded song, with a signed address."""
    return make_item(
        number, artwork=f"{server.url}/{number}?X-Amz-Signature={signature}")


def wait_for(qtbot, loader, item, size=88):
    """Wait for the artwork of an item, asking for it as the lists do."""
    qtbot.waitUntil(lambda: loader.get(item, size) is not None)
    assert loader.get(item, size).width() == min(size, 8)


def test_download(qtbot, backend, server):
    """A picture is downloaded once, and is on disk the next time."""
    item = make_item(1, artwork=server.url + "/{w}x{h}.{f}")
    loader = ArtworkLoader(backend)
    assert loader.get(make_item(2), 88) is None
    assert loader.get(item, 88) is None
    with qtbot.waitSignal(loader.loaded):
        assert loader.get(item, 88) is None
    wait_for(qtbot, loader, item)
    wait_for(qtbot, ArtworkLoader(backend), item)
    assert server.requests == {"/88x88.jpg": 1}


def test_memory_limit(qtbot, backend, server, monkeypatch):
    """Those that were seen before the others come back from the disk."""
    songs = [make_item(number, artwork=f"{server.url}/{number}")
             for number in range(4)]
    monkeypatch.setattr(artwork, "MAX_BYTES", 3 * 8 * 8 * 4)
    loader = ArtworkLoader(backend)
    for song in songs[:3]:
        wait_for(qtbot, loader, song)
    assert loader.used_bytes == artwork.MAX_BYTES
    assert loader.get(songs[0], 88)
    wait_for(qtbot, loader, songs[3])
    assert [key for key, _size in loader.pixmaps] == [
        songs[number]["artwork"] for number in (2, 0, 3)]
    assert loader.used_bytes == artwork.MAX_BYTES
    wait_for(qtbot, loader, songs[1])
    assert loader.used_bytes == artwork.MAX_BYTES
    assert server.requests.total() == 4


def test_sizes(qtbot, backend, server):
    """A picture is downloaded once, and is no bigger than it is shown."""
    song = uploaded(server, 1, "x")
    loader = ArtworkLoader(backend)
    for size in (4, 8):
        assert loader.get(song, size) is None
    for size in (4, 8, 2):
        wait_for(qtbot, loader, song, size)
    assert server.requests.total() == 1
    assert loader.used_bytes == (16 + 64 + 4) * 4
    assert not loader.asked and not loader.waiting


@pytest.mark.parametrize("failure", [503, 429, "cut"])
def test_failed_download(qtbot, backend, server, failure):
    """A download that fails is repeated if the picture is still seen."""
    item = make_item(1, artwork=server.url + "/1")
    server.failures["/1"] = failure
    loader = ArtworkLoader(backend)
    loader.get(item, 88)
    for count in (1, 2):
        with qtbot.waitSignal(loader.loaded):
            pass
        assert server.requests["/1"] == count
        assert loader.get(item, 88) is None
    server.failures.clear()
    wait_for(qtbot, loader, item)
    assert not loader.failures


def test_unreachable_server(qtbot, backend, server):
    """The pictures arrive when the network is back."""
    item = make_item(1, artwork=server.url + "/1")
    loader = ArtworkLoader(backend)
    url = item["artwork"]
    item["artwork"] = "http://127.0.0.1:1/1"
    with qtbot.waitSignal(loader.loaded):
        loader.get(item, 88)
    assert not loader.asked
    item["artwork"] = url
    wait_for(qtbot, loader, item)


def test_missing_picture(qtbot, backend, server):
    """A picture that does not exist is not asked for again."""
    item = make_item(1, artwork=server.url + "/1")
    server.failures["/1"] = 404
    loader = ArtworkLoader(backend)
    with qtbot.assertNotEmitted(loader.loaded, wait=300):
        loader.get(item, 88)
    for size in (88, 600):
        assert loader.get(item, size) is None
    qtbot.wait(100)
    assert server.requests["/1"] == 1


def test_waits(qtbot, backend, monkeypatch):
    """Each wait is longer than the previous one, up to a limit."""
    waits = []
    monkeypatch.setattr(artwork, "RETRY_MS", 30000)
    monkeypatch.setattr(
        artwork.QTimer, "singleShot", lambda wait, *_args: waits.append(wait))
    loader = ArtworkLoader(backend)
    for _ in range(6):
        loader._retry_later("x")
    assert waits == [30000, 60000, 120000, 240000, 300000, 300000]


def test_expired_address(qtbot, backend, server):
    """The uploaded songs with an old address are asked for together."""
    songs = [uploaded(server, number, "old") for number in (1, 2)]
    server.failures = {
        f"/{number}?X-Amz-Signature=old": 406 for number in (1, 2)}
    loader = ArtworkLoader(backend)
    for song in songs:
        assert loader.get(song, 88) is None
    qtbot.waitUntil(lambda: bool(backend.requests))
    [(path, params, _callback)] = backend.requests
    assert path == LIBRARY_SONGS
    assert sorted(params["ids"].split(",")) == ["i.1", "i.2"]
    backend.reply([uploaded(server, number, "new") for number in (1, 2)])
    for song in songs:
        wait_for(qtbot, loader, song)
        # The bar and the panel do not have to download it.
        wait_for(qtbot, loader, song, 600)
    # The next time they are on disk, with any signature.
    loader = ArtworkLoader(backend)
    wait_for(qtbot, loader, songs[0])
    wait_for(qtbot, loader, uploaded(server, 2, "newer"))
    assert len(backend.requests) == 1
    assert server.requests.total() == 4


@pytest.mark.parametrize("query", ["", "?X-Amz-Signature=old"])
def test_pictures_of_older_versions(qtbot, backend, server, query):
    """Those that the older versions left on disk are still used."""
    song = make_item(1, artwork=f"{server.url}/1{query}")
    loader = ArtworkLoader(backend)
    manager = QNetworkAccessManager(loader)
    manager.setCache(loader.cache)
    with qtbot.waitSignal(manager.finished):
        manager.get(QNetworkRequest(QUrl(song["artwork"])))
    server.failures[f"/1{query}"] = 406
    wait_for(qtbot, loader, song)
    assert server.requests.total() == 1


def test_expired_address_without_player(qtbot, backend, server):
    """The songs are not asked for until the web player is ready."""
    song = uploaded(server, 1, "old")
    server.failures["/1?X-Amz-Signature=old"] = 406
    backend.has_player = False
    loader = ArtworkLoader(backend)
    loader.get(song, 88)
    qtbot.waitUntil(lambda: bool(loader.expired))
    qtbot.wait(150)
    assert not backend.requests
    backend.has_player = True
    backend.ready.emit(True)
    backend.reply([uploaded(server, 1, "new")])
    wait_for(qtbot, loader, song)


@pytest.mark.parametrize("reply", [
    {"error": "Forbidden"}, {"items": []},
    {"items": [make_item(1, artwork="")]}])
def test_no_new_address(qtbot, backend, server, reply):
    """If there is no other address, it is tried again after a while."""
    song = uploaded(server, 1, "old")
    server.failures["/1?X-Amz-Signature=old"] = 406
    loader = ArtworkLoader(backend)
    loader.get(song, 88)
    qtbot.waitUntil(lambda: bool(backend.requests))
    with qtbot.waitSignal(loader.loaded):
        backend.requests[0][2](reply)
    assert loader.get(song, 88) is None
    qtbot.waitUntil(lambda: len(backend.requests) == 2)
    backend.reply([uploaded(server, 1, "new")])
    wait_for(qtbot, loader, song)


def test_refused_new_address(qtbot, backend, server):
    """The songs are not asked for without end."""
    song = uploaded(server, 1, "old")
    server.failures = {
        f"/1?X-Amz-Signature={name}": 406 for name in ("old", "new")}
    loader = ArtworkLoader(backend)
    loader.get(song, 88)
    qtbot.waitUntil(lambda: bool(backend.requests))
    with qtbot.waitSignal(loader.loaded):
        backend.reply([uploaded(server, 1, "new")])
    assert len(backend.requests) == 1
    assert server.requests.total() == 2


def test_expired_address_of_a_list(qtbot, backend, server):
    """What is not a song is seen when its list has another address."""
    album = {**uploaded(server, 1, "old"), "id": "l.1"}
    server.failures["/1?X-Amz-Signature=old"] = 406
    loader = ArtworkLoader(backend)
    with qtbot.waitSignal(loader.loaded):
        loader.get(album, 88)
    wait_for(qtbot, loader, {**uploaded(server, 1, "new"), "id": "l.1"})
    assert not backend.requests

"""Tests of the bridge with a real web page and a fake MusicKit."""

import json
import os
import shutil
import signal
from pathlib import Path

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtGui import QImage

from koei import backend as backend_module
from koei.backend import Backend

PAGE = Path(__file__).with_name("fake_player.html")
TIMEOUT = 30000


@pytest.fixture
def open_page(qtbot):
    """Return a function that creates a backend for a page."""
    backends = []

    def open_page(path=PAGE):
        backends.append(Backend(QUrl.fromLocalFile(str(path)).toString()))
        return backends[-1]

    yield open_page
    for backend in backends:
        backend.blockSignals(True)
        backend.shutdown()


@pytest.fixture
def web(qtbot, open_page):
    """Return a backend whose page is ready."""
    backend = open_page()
    with qtbot.waitSignal(backend.ready, timeout=TIMEOUT) as ready:
        pass
    assert ready.args == [True]
    return backend


def test_playback(qtbot, web):
    """Songs start, with their catalog version if needed, and pause."""
    web.command("enqueue", ["i.1", "i.2"], ["1", "2"], "end")
    qtbot.waitUntil(web.is_playing, timeout=TIMEOUT)
    assert web.state["item"]["title"] == "Song 1"
    web.toggle()
    qtbot.waitUntil(lambda: not web.is_playing(), timeout=TIMEOUT)
    web.command("volume", 0.25)
    qtbot.waitUntil(lambda: web.state["volume"] == 0.25, timeout=TIMEOUT)


def test_close_window(qtbot, web):
    """The music goes on when the window of the web player is closed."""
    web.command("enqueue", ["1"], ["1"], "end")
    qtbot.waitUntil(web.is_playing, timeout=TIMEOUT)
    for _ in range(2):
        web.view.show()
        assert web.view.close()
        assert not web.view.isVisible()
        assert web.page.lifecycleState() == web.page.LifecycleState.Active
    web.command("volume", 0.25)
    qtbot.waitUntil(lambda: web.state["volume"] == 0.25, timeout=TIMEOUT)
    assert web.is_playing()


def test_pictures_of_the_page(qtbot, open_page, tmp_path):
    """They are only loaded while the window of the web player is seen."""
    image = QImage(8, 8, QImage.Format.Format_RGB32)
    assert image.save(str(tmp_path / "picture.png"))
    path = tmp_path / "page.html"
    path.write_text("<img src='picture.png?1'>")
    backend = open_page(path)
    with qtbot.waitSignal(backend.page.loadFinished, timeout=TIMEOUT):
        pass

    def widths():
        found = []
        backend.page.runJavaScript(
            "JSON.stringify(Array.from("
            "document.images, image => image.naturalWidth))",
            0, found.append)
        qtbot.waitUntil(lambda: bool(found), timeout=TIMEOUT)
        return json.loads(found[0])

    assert widths() == [0]
    backend.view.show()
    qtbot.waitUntil(lambda: widths() == [8], timeout=TIMEOUT)
    backend.view.close()
    qtbot.wait(300)  # The page is told a little later.
    backend.page.runJavaScript(
        "document.body.append(new Image());"
        "document.images[1].src = 'picture.png?2';")
    qtbot.wait(300)
    assert widths() == [8, 0]
    backend.view.show()
    qtbot.waitUntil(lambda: widths() == [8, 8], timeout=TIMEOUT)


def test_cache_size(qtbot, open_page):
    """The page does not take all the disk that Chromium would like."""
    backend = open_page()
    assert backend.profile.httpCacheMaximumSize() == 500 * 2**20


def test_unknown_duration(qtbot, web):
    """The length of the song is used until the player knows the duration."""
    web.page.runJavaScript(
        "music.nowPlayingItem = {id: '1', playbackDuration: 65000};"
        "music.currentPlaybackDuration = Infinity;"
        "music.currentPlaybackTime = NaN;")
    qtbot.waitUntil(lambda: bool(web.state.get("item")), timeout=TIMEOUT)
    assert web.state["duration"] == 65
    assert web.state["position"] == 0
    web.page.runJavaScript("music.nowPlayingItem.playbackDuration = Infinity")
    qtbot.waitUntil(lambda: web.state["duration"] == 0, timeout=TIMEOUT)
    assert web.state["item"]["duration"] == 0


def test_requests(qtbot, web):
    """Replies and errors reach the callback of their request."""
    replies = []
    web.request("/v1/{storefront}/search", {"term": 'a "b"'}, replies.append)
    qtbot.waitUntil(lambda: len(replies) == 1, timeout=TIMEOUT)
    assert replies[0]["items"][0]["id"] == "/v1/es/search"
    assert replies[0]["items"][0]["title"] == 'a "b"'
    assert replies[0]["next"] == "/next?offset=25"
    web.request("/fail", {}, replies.append)
    qtbot.waitUntil(lambda: len(replies) == 2, timeout=TIMEOUT)
    assert replies[1]["error"] == "Not found"
    # MusicKit does not fail if it is Apple who refuses to answer.
    web.request("/refused", {}, replies.append)
    qtbot.waitUntil(lambda: len(replies) == 3, timeout=TIMEOUT)
    assert replies[2]["error"] == "Upstream Service Error"
    web.request("/empty", {}, replies.append)
    qtbot.waitUntil(lambda: len(replies) == 4, timeout=TIMEOUT)
    assert replies[3]["items"] == [] and "error" not in replies[3]


def ask(qtbot, web, *request):
    """Make a request and return the reply."""
    replies = []
    web.request(*request, replies.append)
    qtbot.waitUntil(lambda: bool(replies), timeout=TIMEOUT)
    return replies[0]


def test_groups_of_results(qtbot, web):
    """All of them arrive, in the order of Apple."""
    reply = ask(qtbot, web, "/v1/search", {
        "types": "albums,songs", "term": "x"})
    assert [item["type"] for item in reply["items"]] == ["songs", "albums"]
    assert reply["next"] == ""
    reply = ask(qtbot, web, "/v1/charts", {"types": "songs"})
    assert [item["title"] for item in reply["items"]] == ["Hit"]
    assert reply["items"][0]["explicit"]
    assert reply["next"] == "/charts?offset=100"


def test_sorts(qtbot, web):
    """Apple tells how a list can be sorted, and what the user has."""
    reply = ask(qtbot, web, "/albums", {"meta": "sorts", "sort": "-dateAdded"})
    assert reply["sorts"] == [
        {"name": "name", "title": "Title"},
        {"name": "-dateAdded", "title": "Recently Added"}]
    assert reply["sort"] == "-dateAdded"
    item, = reply["items"]
    assert item["added"] == "2024-05-06T07:08:09Z" and not item["explicit"]
    assert item["canEdit"] and item["inLibrary"] and item["favorite"]


def test_suggestions(qtbot, web):
    """Only the terms are kept."""
    replies = []
    web.request_suggestions("radio", replies.append)
    qtbot.waitUntil(lambda: bool(replies), timeout=TIMEOUT)
    assert replies[0]["terms"] == ["radio one", "radio two"]


def write(qtbot, web, written):
    """Change something in the account and return the reply."""
    run(qtbot, web, f"music.api.written = {json.dumps(written)}, 0")
    replies = []
    web.write("POST", "/v1/me/library", {"ids[songs]": "1"}, None,
              replies.append)
    qtbot.waitUntil(lambda: bool(replies), timeout=TIMEOUT)
    return replies[0]


def test_write(qtbot, web):
    """Apple answers nothing if it goes well, or else the reason."""
    reply = write(qtbot, web, {"ok": True, "status": 202, "text": ""})
    assert "error" not in reply and reply["items"] == []
    path, options = run(qtbot, web, "music.api.writes[0]")
    assert path == "/v1/me/library"
    assert options == {"method": "POST", "params": {"ids[songs]": "1"}}
    created = {"data": [{"id": "p.1", "type": "library-playlists",
                         "attributes": {"name": "New"}}]}
    reply = write(qtbot, web, {
        "ok": True, "status": 201, "text": json.dumps(created)})
    assert reply["items"][0]["title"] == "New"
    problem = {"errors": [{"title": "Forbidden", "status": "403"}]}
    reply = write(qtbot, web, {
        "ok": False, "status": 403, "text": json.dumps(problem)})
    assert (reply["error"], reply["status"]) == ("Forbidden", "403")
    reply = write(qtbot, web, {
        "ok": False, "status": 502, "text": "<h1>Bad Gateway</h1>"})
    assert reply["error"] == "HTTP 502"


def test_pictures_of_the_artists(qtbot, web):
    """Those of the library have the picture of the catalog, if there is."""
    replies = []
    web.request("/v1/me/library/artists", {}, replies.append)
    qtbot.waitUntil(lambda: bool(replies), timeout=TIMEOUT)
    assert [(item["title"], item["artwork"], item["catalogId"])
            for item in replies[0]["items"]] == [("One", "picture", "1"),
                                                 ("Two", "", "")]


def test_albums_with_their_songs(qtbot, web):
    """They only have them if all of them are there."""
    replies = []
    web.request("/v1/catalog/{storefront}/artists/1/albums",
                {"include": "tracks"}, replies.append)
    qtbot.waitUntil(lambda: bool(replies), timeout=TIMEOUT)
    full, long, plain = replies[0]["items"]
    assert [(song["id"], song["type"], song["track"], song["playable"])
            for song in full["tracks"]] == [
        ("1", "songs", 7, True), ("2", "songs", 8, False)]
    assert "tracks" not in long and "tracks" not in plain


def test_queue_is_not_copied(qtbot, web, queue):
    """All the receivers have the same one, since it may be very long."""
    received = []
    for _receiver in range(2):
        web.queue_changed.connect(lambda data: received.append(data))
    fill(qtbot, web, queue, ["1", "2"])
    assert received[-1] is received[-2]


def test_request_lyrics(qtbot, web):
    """The lyrics of a song arrive, and are empty if it has none."""
    replies = []
    web.request_lyrics("1", replies.append)
    qtbot.waitUntil(lambda: len(replies) == 1, timeout=TIMEOUT)
    assert replies[0]["ttml"] == "<tt/>"
    web.request_lyrics("2", replies.append)
    qtbot.waitUntil(lambda: len(replies) == 2, timeout=TIMEOUT)
    assert replies[1]["ttml"] == ""


def test_command_error(qtbot, web):
    """A command that fails is reported."""
    with qtbot.waitSignal(web.failed, timeout=TIMEOUT) as failed:
        web.command("enqueue", ["i.1"], ["i.1"], "end")
    assert "NOT_FOUND" in failed.args[0] and "i.1" in failed.args[0]


def test_reload_answers_pending_requests(qtbot, web):
    """Requests lost when the page is loaded again end with an error."""
    replies = []
    web.pending[99] = replies.append
    web.page.triggerAction(web.page.WebAction.Reload)
    qtbot.waitUntil(lambda: bool(replies), timeout=TIMEOUT)
    assert replies == [{"error": "The page was reloaded"}]


@pytest.mark.parametrize("song", ["1", "auto"])
@pytest.mark.parametrize(("command", "playback"), [("stop", 0), ("pause", 3)])
def test_halt_while_starting(qtbot, web, song, command, playback):
    """Stop and Pause also work while a song is being prepared."""
    web.command("enqueue", [song], [song], "end")
    web.command(command)
    qtbot.wait(1200)
    assert web.state["playback"] == playback
    web.command("jump", 0)
    qtbot.waitUntil(web.is_playing, timeout=TIMEOUT)


@pytest.mark.parametrize(("commands", "playback"), [
    ([], 2), (["pause"], 3), (["pause", "play"], 2)])
def test_pause_while_waiting(qtbot, web, queue, commands, playback):
    """The song does not go on by itself when the network gives the rest."""
    fill(qtbot, web, queue, ["1", "2"])
    run(qtbot, web, "Object.assign(music, {playbackState: 8}), 0")
    for command in commands:
        web.command(command)
        # The user sees it at once.
        assert web.is_playing() == (command == "pause")
        qtbot.waitUntil(
            lambda: web.is_playing() == (command == "play"), timeout=TIMEOUT)
    run(qtbot, web, "music.play(), music.tell('playbackStateDidChange'), 0")
    assert run(qtbot, web, "music.playbackState") == playback
    # Only that pause was late, not the following times that the music sounds.
    run(qtbot, web, "music.play(), music.tell('playbackStateDidChange'), 0")
    assert run(qtbot, web, "music.playbackState") == 2


def test_last_song_wins(qtbot, web, queue):
    """Stopping one song does not affect the one chosen afterwards."""
    fill(qtbot, web, queue, ["1", "2"])
    web.command("jump", 0)
    web.command("stop")
    web.command("jump", 1)
    qtbot.wait(1200)
    assert web.is_playing()
    assert web.state["item"]["id"] == "2"


@pytest.fixture
def queue(web):
    """Return the queue, which follows the one of the page."""
    queue = {"position": -1, "ids": []}
    web.queue_changed.connect(lambda data: queue.update(
        position=data["position"], ids=[item["id"] for item in data["items"]]))
    return queue


def fill(qtbot, web, queue, songs):
    """Play a queue with some songs."""
    web.command("enqueue", songs, songs, "end")
    qtbot.waitUntil(
        lambda: queue["ids"] == songs and web.is_playing(), timeout=TIMEOUT)


def test_enqueue(qtbot, web, queue):
    """Songs go to the end or after the current one, in order."""
    fill(qtbot, web, queue, ["1", "2"])
    # Without waiting, as when the user is quick.
    web.command("enqueue", ["3"], ["3"], "end")
    web.command("enqueue", ["4", "5"], ["4", "5"], "following")
    web.command("enqueue", ["6"], ["6"], "end")
    expected = ["1", "4", "5", "2", "3", "6"]
    qtbot.waitUntil(lambda: queue["ids"] == expected, timeout=TIMEOUT)
    assert queue["position"] == 0


@pytest.mark.parametrize(("place", "position"), [
    ("end", 0), ("following", 0), ("now", 1)])
def test_enqueue_many(qtbot, web, queue, place, position):
    """Long lists keep their order, without the songs that are unknown."""
    fill(qtbot, web, queue, ["a"])
    songs = [str(number) for number in range(250)]
    songs[120] = "i.120"
    with qtbot.waitSignal(web.failed, timeout=TIMEOUT):
        web.command("enqueue", songs, songs, place)
    del songs[120]
    qtbot.waitUntil(
        lambda: queue == {"position": position, "ids": ["a", *songs]},
        timeout=TIMEOUT)


# The one of the library is not found, so it is asked for with the other id.
REPEATED_SONGS = ["1", "1", "2", "i.3", "3", "2"]
REPEATED_IDS = ["1", "1", "2", "3", "3", "2"]


@pytest.mark.parametrize(("place", "position", "ids"), [
    ("end", 0, ["a", "b", *REPEATED_IDS]),
    ("following", 0, ["a", *REPEATED_IDS, "b"]),
    ("now", 1, ["a", *REPEATED_IDS, "b"])])
def test_enqueue_repeated_songs(qtbot, web, queue, place, position, ids):
    """A song is added as many times as it is in the list."""
    fill(qtbot, web, queue, ["a", "b"])
    web.command("enqueue", REPEATED_SONGS, REPEATED_IDS, place)
    qtbot.waitUntil(lambda: queue == {"position": position, "ids": ids},
                    timeout=TIMEOUT)


def add_in_pairs(web):
    """Make the songs be added two by two."""
    web.page.runJavaScript("__player.limits.group = 2")


def test_play_now(qtbot, web, queue):
    """Some songs interrupt the current one, and the queue goes on later."""
    fill(qtbot, web, queue, ["1", "2"])
    add_in_pairs(web)
    web.command("enqueue", ["3", "4", "5"], ["3", "4", "5"], "now")
    # They sound before the last ones arrive.
    qtbot.waitUntil(lambda: playing(web, "3"), timeout=TIMEOUT)
    qtbot.waitUntil(lambda: queue == {
        "position": 1, "ids": ["1", "3", "4", "5", "2"]}, timeout=TIMEOUT)


@pytest.mark.parametrize(("command", "playback"), [("pause", 3), ("stop", 0)])
def test_halt_before_playing_now(qtbot, web, queue, command, playback):
    """The songs are added, but they do not sound."""
    fill(qtbot, web, queue, ["1", "2"])
    web.command("enqueue", ["3"], ["3"], "now")
    web.command(command)
    qtbot.waitUntil(lambda: queue["ids"] == ["1", "3", "2"], timeout=TIMEOUT)
    qtbot.wait(600)
    assert web.state["playback"] == playback and queue["position"] == 0


def test_play_now_without_answer(qtbot, web, queue):
    """Nothing changes if the songs cannot be added."""
    restore(web, 1, ["1", "2"], playing=False)
    qtbot.waitUntil(lambda: bool(web.state.get("item")), timeout=TIMEOUT)
    run(qtbot, web, "music.refuse = () => 'network', 0")
    with qtbot.waitSignal(web.failed, timeout=TIMEOUT):
        web.command("enqueue", ["3"], ["3"], "now")
    qtbot.wait(300)
    assert web.state["item"]["id"] == "2" and web.state["position"] == 40
    assert run(qtbot, web, "music.playbackState") == 0
    assert not web.state["canUndo"]
    web.toggle()
    qtbot.waitUntil(lambda: playing(web, "2"), timeout=TIMEOUT)


def test_add_before_the_current_song(qtbot, web, queue):
    """The position follows its song if the user has gone further."""
    fill(qtbot, web, queue, ["1", "2"])
    add_in_pairs(web)
    web.command("enqueue", ["3", "4", "5"], ["3", "4", "5"], "following")
    qtbot.waitUntil(lambda: len(queue["ids"]) == 4, timeout=TIMEOUT)
    run(qtbot, web, "music.queue.position = 3, 0")
    qtbot.waitUntil(lambda: queue == {
        "position": 4, "ids": ["1", "3", "4", "5", "2"]}, timeout=TIMEOUT)


def test_remove_while_adding(qtbot, web, queue):
    """The rest goes after those that are left."""
    fill(qtbot, web, queue, ["1", "2"])
    add_in_pairs(web)
    web.command("enqueue", ["3", "4", "5"], ["3", "4", "5"], "following")
    qtbot.waitUntil(lambda: len(queue["ids"]) == 4, timeout=TIMEOUT)
    web.command("arrange", ["1", "3", "4", "2"], [0, 1, 3])
    qtbot.waitUntil(
        lambda: queue["ids"] == ["1", "3", "5", "2"], timeout=TIMEOUT)


def run(qtbot, web, script):
    """Run a script in the page and return its value."""
    values = []
    web.page.runJavaScript(f"JSON.stringify([{script}])", values.append)
    qtbot.waitUntil(lambda: bool(values), timeout=TIMEOUT)
    return json.loads(values[0])[0]


@pytest.mark.parametrize(("refusal", "error"), [
    ("429", "Apple Music has received too many requests. Try again in a few "
     "minutes."), ("network", "No network")])
def test_refused_additions(qtbot, web, refusal, error):
    """Songs that are refused are not taken as unknown one by one."""
    run(qtbot, web, f"music.refuse = () => '{refusal}', 0")
    songs = [str(number) for number in range(100)]
    with qtbot.waitSignal(web.failed, timeout=TIMEOUT) as failed:
        web.command("enqueue", songs, songs, "end")
    assert failed.args == [error]
    assert run(qtbot, web, "music.requests.length") == 1


def test_song_that_exists_but_is_not_found(qtbot, web, queue):
    """It is left out after asking for it twice, and the others play."""
    run(qtbot, web, "music.hidden = '2', 0")
    with qtbot.waitSignal(web.failed, timeout=TIMEOUT):
        web.command("enqueue", ["1", "2", "3"], ["1", "2", "3"], "end")
    qtbot.waitUntil(lambda: queue["ids"] == ["1", "3"], timeout=TIMEOUT)
    assert run(qtbot, web, "music.requests") == [
        ["1", "2", "3"], ["1", "2", "3"], ["1", "3"]]


def test_arrange(qtbot, web, queue):
    """The current song goes on while others are moved or removed."""
    fill(qtbot, web, queue, ["1", "2", "3", "4"])
    web.command("arrange", ["1", "2", "3", "4"], [3, 0, 2])
    qtbot.waitUntil(lambda: queue["ids"] == ["4", "1", "3"], timeout=TIMEOUT)
    assert queue["position"] == 1
    assert web.is_playing() and web.state["item"]["id"] == "1"
    # The user was seeing another queue.
    web.command("arrange", ["1", "2"], [0])
    qtbot.wait(300)
    assert queue["ids"] == ["4", "1", "3"]


def undo(qtbot, web, queue, *ids, command="undo"):
    """Undo a change and check which songs the queue has then."""
    web.command(command)
    qtbot.waitUntil(lambda: queue["ids"] == [*ids], timeout=TIMEOUT)


def redo(qtbot, web, queue, *ids):
    """Make a change again and check the queue."""
    undo(qtbot, web, queue, *ids, command="redo")


def set_time(qtbot, web, second):
    """Move the song that is playing."""
    web.command("seek", second)
    qtbot.waitUntil(
        lambda: web.state["position"] == second, timeout=TIMEOUT)


def test_undo(qtbot, web, queue):
    """The changes are undone one by one, while the music goes on."""
    fill(qtbot, web, queue, ["1", "2", "3"])
    web.command("arrange", ["1", "2", "3"], [2, 0, 1])
    web.command("arrange", ["3", "1", "2"], [0, 1])
    web.command("enqueue", ["4", "5"], ["4", "5"], "following")
    qtbot.waitUntil(
        lambda: queue["ids"] == ["3", "1", "4", "5"], timeout=TIMEOUT)
    assert web.state["canUndo"] and not web.state["canRedo"]
    undo(qtbot, web, queue, "3", "1")
    undo(qtbot, web, queue, "3", "1", "2")
    undo(qtbot, web, queue, "1", "2", "3")
    assert queue["position"] == 0 and playing(web, "1")
    redo(qtbot, web, queue, "3", "1", "2")
    redo(qtbot, web, queue, "3", "1")
    assert queue["position"] == 1 and playing(web, "1")
    assert web.state["canUndo"] and web.state["canRedo"]
    # Another change takes the place of those that were undone.
    web.command("arrange", ["3", "1"], [1, 0])
    qtbot.waitUntil(lambda: queue["ids"] == ["1", "3"], timeout=TIMEOUT)
    assert not web.state["canRedo"]
    assert run(qtbot, web, "music.stops || 0") == 0


def test_nothing_to_undo(qtbot, web, queue):
    """What does not change the queue is not undone, nor too much."""
    web.command("undo")
    web.command("redo")
    run(qtbot, web, "__player.limits.changes = 2, 0")
    fill(qtbot, web, queue, ["1", "2"])
    web.command("arrange", ["1", "2"], [0, 1])
    web.command("shuffle", False)
    undo(qtbot, web, queue)
    qtbot.waitUntil(lambda: not web.state["canUndo"], timeout=TIMEOUT)
    redo(qtbot, web, queue, "1", "2")
    web.command("arrange", ["1", "2"], [1, 0])
    web.command("arrange", ["2", "1"], [1])
    undo(qtbot, web, queue, "2", "1")
    undo(qtbot, web, queue, "1", "2")
    assert not web.state["canUndo"]


def test_undo_play_now(qtbot, web, queue):
    """The song that was interrupted goes on from the same point."""
    fill(qtbot, web, queue, ["1", "2"])
    set_time(qtbot, web, 60)
    web.command("enqueue", ["3"], ["3"], "now")
    qtbot.waitUntil(lambda: playing(web, "3"), timeout=TIMEOUT)
    undo(qtbot, web, queue, "1", "2")
    qtbot.waitUntil(lambda: playing(web, "1"), timeout=TIMEOUT)
    assert web.state["position"] == 60 and queue["position"] == 0
    redo(qtbot, web, queue, "1", "3", "2")
    qtbot.waitUntil(lambda: playing(web, "3"), timeout=TIMEOUT)
    # If the queue has gone on, so does the music.
    web.command("jump", 2)
    qtbot.waitUntil(lambda: playing(web, "2"), timeout=TIMEOUT)
    undo(qtbot, web, queue, "1", "2")
    assert queue["position"] == 1 and playing(web, "2")


def test_undo_the_removal_of_the_current_song(qtbot, web, queue):
    """It sounds again, instead of the one that took its place."""
    fill(qtbot, web, queue, ["1", "2"])
    set_time(qtbot, web, 60)
    web.command("arrange", ["1", "2"], [1])
    qtbot.waitUntil(lambda: playing(web, "2"), timeout=TIMEOUT)
    undo(qtbot, web, queue, "1", "2")
    qtbot.waitUntil(lambda: playing(web, "1"), timeout=TIMEOUT)
    assert web.state["position"] == 60 and queue["position"] == 0


@pytest.mark.parametrize("was_playing", [True, False])
def test_undo_clear(qtbot, web, queue, was_playing):
    """The queue comes back, with its music if it had any."""
    fill(qtbot, web, queue, ["1", "2"])
    set_time(qtbot, web, 60)
    if not was_playing:
        web.command("pause")
    web.command("arrange", ["1", "2"], [])
    qtbot.waitUntil(lambda: not queue["ids"], timeout=TIMEOUT)
    undo(qtbot, web, queue, "1", "2")
    qtbot.waitUntil(lambda: bool(web.state["item"]), timeout=TIMEOUT)
    qtbot.wait(600)
    assert web.is_playing() == was_playing
    assert web.state["item"]["id"] == "1" and web.state["position"] == 60
    redo(qtbot, web, queue)
    qtbot.waitUntil(lambda: not web.is_playing(), timeout=TIMEOUT)
    assert queue["position"] == -1


@pytest.mark.parametrize("paused", [True, False])
def test_undo_replace(qtbot, web, queue, paused):
    """The previous queue comes back, but not its music if it is paused."""
    fill(qtbot, web, queue, ["1", "2"])
    web.command("jump", 1)
    qtbot.waitUntil(lambda: playing(web, "2"), timeout=TIMEOUT)
    set_time(qtbot, web, 60)
    web.command("replace", ["3", "4"], ["3", "4"])
    qtbot.waitUntil(lambda: playing(web, "3"), timeout=TIMEOUT)
    if paused:
        web.command("pause")
    undo(qtbot, web, queue, "1", "2")
    qtbot.waitUntil(lambda: queue["position"] == 1, timeout=TIMEOUT)
    qtbot.wait(600)
    assert web.is_playing() == (not paused)
    assert web.state["item"]["id"] == "2" and web.state["position"] == 60


def test_undo_what_apple_refused(qtbot, web, queue):
    """A queue is not lost if the one that replaces it does not arrive."""
    fill(qtbot, web, queue, ["1", "2"])
    run(qtbot, web, "music.refuse = () => 'network', 0")
    with qtbot.waitSignal(web.failed, timeout=TIMEOUT):
        web.command("replace", ["3"], ["3"])
    qtbot.waitUntil(lambda: not queue["ids"], timeout=TIMEOUT)
    undo(qtbot, web, queue, "1", "2")


def test_undo_when_something_else_has_changed(qtbot, web, queue):
    """The songs that the player has added by itself stay."""
    fill(qtbot, web, queue, ["1", "2", "3"])
    web.command("arrange", ["1", "2", "3"], [0, 2])
    web.command("enqueue", ["4"], ["4"], "end")
    qtbot.waitUntil(lambda: queue["ids"] == ["1", "3", "4"], timeout=TIMEOUT)
    run(qtbot, web, "music.queue.splice(3, 0, [{id: '5', type: 'song'}]),"
        "music.queue.splice(0, 0, [{id: '0', type: 'song'}]),"
        "music.queue.position = 1, 0")
    qtbot.waitUntil(lambda: len(queue["ids"]) == 5, timeout=TIMEOUT)
    undo(qtbot, web, queue, "0", "1", "3", "5")
    undo(qtbot, web, queue, "0", "1", "2", "3", "5")
    assert queue["position"] == 1 and playing(web, "1")


def test_undo_shuffle(qtbot, web, queue):
    """The order that the songs had is not lost."""
    fill(qtbot, web, queue, ["1", "2", "3"])
    web.command("arrange", ["1", "2", "3"], [1, 0, 2])
    web.command("shuffle", True)
    qtbot.waitUntil(lambda: queue["ids"] == ["1", "3", "2"], timeout=TIMEOUT)
    assert web.state["shuffle"]
    undo(qtbot, web, queue, "2", "1", "3")
    assert not web.state["shuffle"] and queue["position"] == 1
    redo(qtbot, web, queue, "1", "3", "2")
    assert web.state["shuffle"] and playing(web, "1")


def test_undo_what_was_arranged_meanwhile(qtbot, web, queue):
    """It is part of the addition during which it was made."""
    fill(qtbot, web, queue, ["1", "2"])
    add_in_pairs(web)
    web.command("enqueue", ["3", "4", "5"], ["3", "4", "5"], "end")
    qtbot.waitUntil(lambda: len(queue["ids"]) == 4, timeout=TIMEOUT)
    web.command("arrange", ["1", "2", "3", "4"], [0, 2, 3])
    qtbot.waitUntil(
        lambda: queue["ids"] == ["1", "3", "4", "5"], timeout=TIMEOUT)
    # Without waiting, as when the user is quick.
    web.command("enqueue", ["6"], ["6"], "end")
    web.command("undo")
    undo(qtbot, web, queue, "1", "2")


@pytest.mark.parametrize("command", ["", "pause", "stop"])
def test_replace(qtbot, web, queue, command):
    """Another queue takes the place of the current one and plays."""
    fill(qtbot, web, queue, ["1", "2", "3"])
    web.command("jump", 2)
    if command:
        web.command(command)
    web.command("replace", ["i.4", "5"], ["4", "5"])
    qtbot.waitUntil(lambda: queue["ids"] == ["4", "5"], timeout=TIMEOUT)
    qtbot.waitUntil(lambda: playing(web, "4"), timeout=TIMEOUT)
    qtbot.wait(600)
    assert playing(web, "4") and queue["position"] == 0


def test_replace_empty_queue(qtbot, web, queue):
    """The saved queue also plays if there was none."""
    web.command("replace", ["1", "2"], ["1", "2"])
    # The page tells the state before the queue.
    qtbot.waitUntil(
        lambda: playing(web, "1")
        and queue == {"position": 0, "ids": ["1", "2"]}, timeout=TIMEOUT)


def test_remove_current(qtbot, web, queue):
    """Without the current song, the next one plays, and then none."""
    fill(qtbot, web, queue, ["1", "2", "3"])
    web.command("arrange", ["1", "2", "3"], [1, 2])
    qtbot.waitUntil(
        lambda: web.state["item"] and web.state["item"]["id"] == "2",
        timeout=TIMEOUT)
    assert queue == {"position": 0, "ids": ["2", "3"]}
    web.command("arrange", ["2", "3"], [])
    qtbot.waitUntil(lambda: not queue["ids"], timeout=TIMEOUT)
    assert not web.is_playing() and queue["position"] == -1
    fill(qtbot, web, queue, ["4"])


def run_until(qtbot, web, songs, script):
    """Play some songs, and then run a script in the page."""
    web.page.runJavaScript(
        "Object.assign(__player.limits, "
        "{halted: 1000, stalled: 2000, delay: 0, attempts: 4})")
    web.command("enqueue", songs, songs, "end")
    qtbot.waitUntil(web.is_playing, timeout=TIMEOUT)
    web.page.runJavaScript(
        "music.currentPlaybackDuration = 100; music.currentPlaybackTime = 50;")
    qtbot.waitUntil(lambda: web.state["position"] == 50, timeout=TIMEOUT)
    qtbot.wait(700)
    web.page.runJavaScript(script)


def playing(web, song):
    """Return whether a song is sounding."""
    item = web.state.get("item")
    return (bool(item) and item["id"] == song
            and web.state["playback"] == 2)


def test_resume_after_the_end(qtbot, web):
    """The next song plays if the player stops at the end of one."""
    run_until(qtbot, web, ["1", "2"], "music.currentPlaybackTime = 99;")
    qtbot.waitUntil(lambda: web.state["position"] == 99, timeout=TIMEOUT)
    qtbot.wait(700)
    web.page.runJavaScript("music.stop()")
    qtbot.waitUntil(lambda: playing(web, "2"), timeout=TIMEOUT)


@pytest.mark.parametrize("script", ["music.stop()", "music.pause()", ""])
def test_resume_in_the_middle(qtbot, web, script):
    """A song that stops or stalls goes on from the same point."""
    run_until(qtbot, web, ["1", "2"],
              "window.jumps = 0; const change = music.changeToMediaAtIndex;"
              "music.changeToMediaAtIndex = function (index) {"
              "  jumps += 1; this.currentPlaybackTime = 0;"
              "  return change.call(this, index); };" + script)
    jumps = []

    def resumed():
        web.page.runJavaScript("jumps", jumps.append)
        return bool(jumps) and jumps[-1] == 1 and playing(web, "1") and (
            web.state["position"] == 50)

    qtbot.waitUntil(resumed, timeout=TIMEOUT)


def test_skip_a_broken_song(qtbot, web):
    """A song that cannot be played does not stop the rest."""
    run_until(qtbot, web, ["1", "2", "3"],
              "music.broken = '2'; music.changeToMediaAtIndex(1);")
    qtbot.waitUntil(lambda: playing(web, "3"), timeout=TIMEOUT)


def test_give_up(qtbot, web):
    """After several failures the user is told."""
    with qtbot.waitSignal(web.failed, timeout=TIMEOUT) as failed:
        run_until(qtbot, web, ["1"],
                  "music.broken = '1'; music.changeToMediaAtIndex(0);"
                  "Object.defineProperty(music.queue, "
                  "'nextPlayableItemIndex', {value: 0});")
    assert failed.args == ["The playback cannot continue: Cannot play"]


@pytest.mark.parametrize("command", ["stop", "pause"])
def test_halted_by_the_user(qtbot, web, command):
    """What the user stops is not resumed."""
    run_until(qtbot, web, ["1", "2"], "")
    web.command(command)
    qtbot.wait(4000)
    assert not web.is_playing()


# The next song starts without any silence.
NEXT_SONG = (
    "music.nowPlayingItem = music.queue.items[1];"
    "music.currentPlaybackTime = 0;")


def tell_time(qtbot, web, script=""):
    """Run a script, and then tell the time of the song as MusicKit does.

    Returns:
        Whether the music goes on.
    """
    return run(qtbot, web, f"""(() => {{
        {script}
        music.tell('playbackTimeDidChange');
        return music.isPlaying;
    }})()""")


@pytest.mark.parametrize(("clock", "expected"), [
    ("_currentTime", 200.5), ("currentTime", 200.5), ("", 201)])
def test_stop_after_the_song(qtbot, web, clock, expected):
    """The music is paused just before the end of the song."""
    run_until(qtbot, web, ["1", "2"], "")
    # The times of MusicKit have no decimals, but those of its player do.
    play_to_the_end = f"""(() => {{
        const player = {{}};
        music._mediaItemPlayback._currentPlayer = player;
        music.nowPlayingItem.playbackDuration = 200790;
        music.currentPlaybackDuration = 201;
        let time = 199;
        while (music.isPlaying && time < 203) {{
          time += 0.25;
          player[{json.dumps(clock)}] = time;
          music.currentPlaybackTime = Math.floor(time);
          music.tell('playbackTimeDidChange');
        }}
        return time;
    }})()"""
    assert run(qtbot, web, play_to_the_end) > 202
    web.command("stopAfterSong", True)
    qtbot.waitUntil(lambda: web.state["stopsAfterSong"], timeout=TIMEOUT)
    assert run(qtbot, web, play_to_the_end) == expected
    qtbot.waitUntil(lambda: web.state["playback"] == 3, timeout=TIMEOUT)
    assert web.state["item"]["id"] == "1" and not web.state["stopsAfterSong"]
    # It is done once, so the music can go on.
    web.command("play")
    qtbot.waitUntil(web.is_playing, timeout=TIMEOUT)
    assert tell_time(qtbot, web)


def test_stop_after_a_song_that_has_ended(qtbot, web):
    """It is paused at once if the page was too busy to do it before."""
    run_until(qtbot, web, ["1", "2"], "music.currentPlaybackTime = 98")
    web.command("stopAfterSong", True)
    qtbot.waitUntil(lambda: web.state["stopsAfterSong"], timeout=TIMEOUT)
    assert tell_time(qtbot, web)
    assert not tell_time(qtbot, web, NEXT_SONG)


def test_stop_chosen_when_a_song_has_just_ended(qtbot, web):
    """It is for the next song, which has already started."""
    run_until(qtbot, web, ["1", "2"], "music.currentPlaybackTime = 98")
    qtbot.waitUntil(lambda: web.state["position"] == 98, timeout=TIMEOUT)
    assert tell_time(qtbot, web, NEXT_SONG)
    web.command("stopAfterSong", True)
    qtbot.waitUntil(lambda: web.state["stopsAfterSong"], timeout=TIMEOUT)
    assert tell_time(qtbot, web)


def test_song_that_is_left_before_its_end(qtbot, web):
    """The one that stops is the following one."""
    run_until(qtbot, web, ["1", "2"], "")
    web.command("stopAfterSong", True)
    web.command("jump", 1)
    qtbot.waitUntil(lambda: playing(web, "2"), timeout=TIMEOUT)
    assert tell_time(qtbot, web, "music.currentPlaybackTime = 0;")
    # Until it is loaded, how long it is is not known.
    for duration in ("0", "NaN", "undefined"):
        assert tell_time(
            qtbot, web, f"music.currentPlaybackDuration = {duration};")
    assert web.state["stopsAfterSong"]
    web.command("stopAfterSong", False)
    qtbot.waitUntil(lambda: not web.state["stopsAfterSong"], timeout=TIMEOUT)


def test_restore_playing(qtbot, web, queue):
    """The previous session goes on from the same point."""
    web.command("restore", ["1", "2", "3"], ["1", "2", "3"], 1, 40, True)
    qtbot.waitUntil(lambda: playing(web, "2"), timeout=TIMEOUT)
    assert web.state["position"] == 40
    assert queue == {"position": 1, "ids": ["1", "2", "3"]}


def test_restore_paused(qtbot, web, queue):
    """A paused session waits, showing its song, until the user plays it."""
    web.command("restore", ["i.1", "2", "3"], ["i.1", "2", "3"], 1, 40, False)
    # The first song is no longer available.
    qtbot.waitUntil(lambda: bool(web.state.get("item")), timeout=TIMEOUT)
    assert queue == {"position": 0, "ids": ["2", "3"]}
    assert not web.is_playing() and web.state["position"] == 40
    web.command("seek", 50)
    qtbot.waitUntil(lambda: web.state["position"] == 50, timeout=TIMEOUT)
    web.command("enqueue", ["4"], ["4"], "end")
    qtbot.waitUntil(lambda: len(queue["ids"]) == 3, timeout=TIMEOUT)
    assert not web.is_playing()
    web.toggle()
    qtbot.waitUntil(lambda: playing(web, "2"), timeout=TIMEOUT)
    assert web.state["position"] == 50


MANY_SONGS = [str(number) for number in range(250)]


def restore(web, position=20, songs=MANY_SONGS, playing=True):
    """Ask for the queue of the previous session."""
    web.command("restore", songs, songs, position, 40, playing)


def refuse(qtbot, web, condition, refusal="network", waits=(100, 100)):
    """Make the requests that fulfil a condition fail."""
    run(qtbot, web, f"Object.assign(__player.limits, {{retries: {[*waits]}}}),"
        f"music.refuse = (ids) => ({condition}) ? '{refusal}' : '', 0")


def test_restore_repeated_songs(qtbot, web, queue):
    """The music goes on in its place, not in another with the same song."""
    with qtbot.waitSignal(web.restored, timeout=TIMEOUT) as restored:
        web.command("restore", REPEATED_SONGS, REPEATED_IDS, 4, 40, True)
    assert restored.args == [{"missing": [], "error": ""}]
    qtbot.waitUntil(lambda: playing(web, "3"), timeout=TIMEOUT)
    assert queue == {"position": 4, "ids": REPEATED_IDS}


@pytest.mark.parametrize("refusal", ["network", "429"])
def test_restore_again(qtbot, web, queue, refusal):
    """What Apple does not give at first is asked for again, in order."""
    run(qtbot, web, "window.failures = 2, 0")
    refuse(qtbot, web, "ids.includes('150') && failures-- > 0", refusal)
    with qtbot.waitSignal(web.restored, timeout=TIMEOUT) as restored:
        restore(web)
    assert restored.args == [{"missing": [], "error": ""}]
    qtbot.waitUntil(lambda: playing(web, "20"), timeout=TIMEOUT)
    assert queue == {"position": 20, "ids": MANY_SONGS}
    assert web.state["position"] == 40


def test_restore_without_some_songs(qtbot, web, queue):
    """The music does not wait for the songs that never come."""
    refuse(qtbot, web, "ids.includes('150')", waits=(100, 3000))
    finished = []
    web.restored.connect(finished.append)
    restore(web)
    qtbot.waitUntil(lambda: playing(web, "20"), timeout=TIMEOUT)
    assert not finished
    qtbot.waitUntil(lambda: bool(finished), timeout=TIMEOUT)
    assert finished == [{
        "missing": [*range(100, 200)], "error": "No network"}]
    assert queue == {
        "position": 20, "ids": MANY_SONGS[:100] + MANY_SONGS[200:]}


def test_restore_without_the_current_song(qtbot, web, queue):
    """Another song does not play by itself in its place."""
    refuse(qtbot, web, "ids.includes('150')", waits=())
    with qtbot.waitSignal(web.restored, timeout=TIMEOUT):
        restore(web, position=150)
    qtbot.waitUntil(lambda: bool(web.state.get("item")), timeout=TIMEOUT)
    qtbot.wait(600)
    assert not web.is_playing() and web.state["position"] == 0
    assert len(queue["ids"]) == 150


@pytest.mark.parametrize(("command", "ids", "missing"), [
    (("replace", ["x"], ["x"]), ["x"], []),
    (("arrange", MANY_SONGS[:100], []), [], []),
    (("enqueue", ["x"], ["x"], "end"),
     [*MANY_SONGS[:100], *MANY_SONGS[200:], "x"], [*range(100, 200)])])
def test_change_while_restoring(qtbot, web, queue, command, ids, missing):
    """The user does not wait for the songs that Apple does not give."""
    refuse(qtbot, web, "ids.includes('150')", waits=(60000, 60000))
    restore(web, playing=False)
    qtbot.waitUntil(lambda: bool(web.state.get("item")), timeout=TIMEOUT)
    with qtbot.waitSignal(web.restored, timeout=5000) as restored:
        web.command(*command)
    assert restored.args[0]["missing"] == missing
    qtbot.waitUntil(lambda: queue["ids"] == ids, timeout=TIMEOUT)
    qtbot.wait(600)
    assert queue["ids"] == ids


@pytest.mark.parametrize(("authorized", "missing"), [
    ("true", []), ("false", [1])])
def test_restore_uploaded_songs(qtbot, web, queue, authorized, missing):
    """They are only forgotten if Apple says that they do not exist."""
    run(qtbot, web, f"music.isAuthorized = {authorized}, 0")
    with qtbot.waitSignal(web.restored, timeout=TIMEOUT) as restored:
        restore(web, position=2, songs=["1", "i.2", "3"])
    assert restored.args[0]["missing"] == missing
    qtbot.waitUntil(lambda: queue == {"position": 1, "ids": ["1", "3"]},
                    timeout=TIMEOUT)


@pytest.fixture
def no_waits(monkeypatch):
    """Load the page again without waiting."""
    monkeypatch.setattr(backend_module, "RETRY_DELAYS_MS", (50, 100))


def put_page(path):
    """Put the page of the player in its place, where it may be being read."""
    page = path.with_suffix(".new")
    shutil.copy(PAGE, page)
    page.replace(path)


def test_start_without_network(qtbot, open_page, no_waits, tmp_path):
    """The page is loaded when it is possible."""
    page = tmp_path / "player.html"
    web = open_page(page)
    with qtbot.waitSignal(web.trouble, timeout=TIMEOUT) as trouble:
        pass
    assert "cannot be reached" in trouble.args[0]
    replies = []
    web.request("/x", {}, replies.append)
    assert not replies
    qtbot.waitUntil(lambda: bool(replies), timeout=1000)
    assert replies == [{"error": "The web player is not ready"}]
    with qtbot.waitSignal(web.ready, timeout=TIMEOUT):
        put_page(page)
    assert not web.retry_timer.isActive() and not web.failed_loads


def test_page_without_player(
        qtbot, open_page, no_waits, monkeypatch, tmp_path):
    """Another page is replaced, unless the user is reading it."""
    monkeypatch.setattr(backend_module, "START_TIMEOUT_MS", 300)
    page = tmp_path / "player.html"
    page.write_text("<p>Sign in to this network</p>")
    web = open_page(page)
    web.view.show()
    with qtbot.assertNotEmitted(web.trouble, wait=2000):
        pass
    with qtbot.waitSignal(web.trouble, timeout=TIMEOUT):
        web.view.close()
    # The player may take longer to start.
    monkeypatch.setattr(backend_module, "START_TIMEOUT_MS", TIMEOUT)
    with qtbot.waitSignal(web.ready, timeout=TIMEOUT):
        put_page(page)


def crash(web):
    """End the process of the page, as when it fails."""
    os.kill(web.page.renderProcessPid(), signal.SIGKILL)


def test_crash(qtbot, web, no_waits):
    """The page is loaded again if it ends, and nothing seems to play."""
    web.command("enqueue", ["1"], ["1"], "end")
    qtbot.waitUntil(web.is_playing, timeout=TIMEOUT)
    replies, was_playing = [], []
    web.pending[99] = replies.append
    web.page_lost.connect(lambda: was_playing.append(web.is_playing()))
    with qtbot.waitSignals([web.trouble, web.ready], timeout=TIMEOUT):
        crash(web)
    assert was_playing == [True] and not web.is_playing()
    assert replies == [{"error": "The page was reloaded"}]
    web.command("enqueue", ["1"], ["1"], "end")
    qtbot.waitUntil(web.is_playing, timeout=TIMEOUT)


def test_repeated_crashes(qtbot, web, no_waits, monkeypatch):
    """It is not loaded for ever."""
    monkeypatch.setattr(backend_module, "MAX_CRASHES", 1)
    with qtbot.waitSignal(web.ready, timeout=TIMEOUT):
        crash(web)
    reasons = []
    web.trouble.connect(reasons.append)
    crash(web)
    qtbot.waitUntil(lambda: len(reasons) == 2, timeout=TIMEOUT)
    assert "keeps stopping" in reasons[-1]
    assert not web.retry_timer.isActive()


def test_failure_of_another_page(qtbot, web, monkeypatch):
    """The player goes on if it is still there."""
    monkeypatch.setattr(backend_module, "SILENCE_MS", 1000)
    with qtbot.assertNotEmitted(web.page_lost, wait=1500):
        web._on_load_finished(False)
    assert web.has_player and not web.check_timer.isActive()
    with qtbot.waitSignal(web.page_lost, timeout=TIMEOUT):
        web.page.load(QUrl("file:///does/not/exist"))

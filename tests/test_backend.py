"""Tests of the bridge with a real web page and a fake MusicKit."""

from pathlib import Path

import pytest
from PySide6.QtCore import QUrl

from koei.backend import Backend

PAGE = Path(__file__).with_name("fake_player.html")
TIMEOUT = 30000


@pytest.fixture
def web(qtbot):
    """Return a backend whose page is ready."""
    backend = Backend(QUrl.fromLocalFile(str(PAGE)).toString())
    with qtbot.waitSignal(backend.ready, timeout=TIMEOUT) as ready:
        pass
    assert ready.args == [True]
    yield backend
    backend.blockSignals(True)
    backend.shutdown()


def test_playback(qtbot, web):
    """Songs start, with their catalog version if needed, and pause."""
    web.command("enqueue", ["i.1", "i.2"], ["1", "2"], False)
    qtbot.waitUntil(web.is_playing, timeout=TIMEOUT)
    assert web.state["item"]["title"] == "Song 1"
    web.toggle()
    qtbot.waitUntil(lambda: not web.is_playing(), timeout=TIMEOUT)
    web.command("volume", 0.25)
    qtbot.waitUntil(lambda: web.state["volume"] == 0.25, timeout=TIMEOUT)


def test_close_window(qtbot, web):
    """The music goes on when the window of the web player is closed."""
    web.command("enqueue", ["1"], ["1"], False)
    qtbot.waitUntil(web.is_playing, timeout=TIMEOUT)
    for _ in range(2):
        web.view.show()
        assert web.view.close()
        assert not web.view.isVisible()
        assert web.page.lifecycleState() == web.page.LifecycleState.Active
    web.command("volume", 0.25)
    qtbot.waitUntil(lambda: web.state["volume"] == 0.25, timeout=TIMEOUT)
    assert web.is_playing()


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


def test_request_lyrics(qtbot, web):
    """The lyrics of a song arrive, or an error if it has none."""
    replies = []
    web.request_lyrics("1", replies.append)
    qtbot.waitUntil(lambda: len(replies) == 1, timeout=TIMEOUT)
    assert replies[0]["ttml"] == "<tt/>"
    web.request_lyrics("2", replies.append)
    qtbot.waitUntil(lambda: len(replies) == 2, timeout=TIMEOUT)
    assert replies[1]["error"] == "Not found"


def test_command_error(qtbot, web):
    """A command that fails is reported."""
    with qtbot.waitSignal(web.failed, timeout=TIMEOUT) as failed:
        web.command("enqueue", ["i.1"], ["i.1"], False)
    assert failed.args == ["NOT_FOUND: i.1"]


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
    web.command("enqueue", [song], [song], False)
    web.command(command)
    qtbot.wait(1200)
    assert web.state["playback"] == playback
    web.command("jump", 0)
    qtbot.waitUntil(web.is_playing, timeout=TIMEOUT)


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
    web.command("enqueue", songs, songs, False)
    qtbot.waitUntil(
        lambda: queue["ids"] == songs and web.is_playing(), timeout=TIMEOUT)


def test_enqueue(qtbot, web, queue):
    """Songs go to the end or after the current one, in order."""
    fill(qtbot, web, queue, ["1", "2"])
    # Without waiting, as when the user is quick.
    web.command("enqueue", ["3"], ["3"], False)
    web.command("enqueue", ["4", "5"], ["4", "5"], True)
    web.command("enqueue", ["6"], ["6"], False)
    expected = ["1", "4", "5", "2", "3", "6"]
    qtbot.waitUntil(lambda: queue["ids"] == expected, timeout=TIMEOUT)
    assert queue["position"] == 0


@pytest.mark.parametrize("following", [False, True])
def test_enqueue_many(qtbot, web, queue, following):
    """Long lists keep their order, without the songs that are unknown."""
    fill(qtbot, web, queue, ["a"])
    songs = [str(number) for number in range(250)]
    songs[120] = "i.120"
    with qtbot.waitSignal(web.failed, timeout=TIMEOUT):
        web.command("enqueue", songs, songs, following)
    del songs[120]
    qtbot.waitUntil(lambda: queue["ids"] == ["a", *songs], timeout=TIMEOUT)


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
    web.command("enqueue", songs, songs, False)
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
    web.command("enqueue", ["4"], ["4"], False)
    qtbot.waitUntil(lambda: len(queue["ids"]) == 3, timeout=TIMEOUT)
    assert not web.is_playing()
    web.toggle()
    qtbot.waitUntil(lambda: playing(web, "2"), timeout=TIMEOUT)
    assert web.state["position"] == 50

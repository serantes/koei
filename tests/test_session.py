"""Tests of the queue that is kept between sessions."""

import json

import pytest
from conftest import make_item

from koei.main_window import MainWindow
from koei.session import load_session, merge_songs


@pytest.fixture
def start(qtbot, backend):
    """Return a function that starts the program with an empty player."""
    sessions = []

    def start(authorized=True):
        # The previous program has ended, but it shares the fake player.
        for session in sessions:
            backend.ready.disconnect(session._on_ready)
            backend.page_lost.disconnect(session._on_page_lost)
            backend.state_changed.disconnect(session._on_state)
            backend.queue_changed.disconnect(session._on_queue)
            backend.restored.disconnect(session._on_restored)
        backend.commands.clear()
        window = MainWindow(backend)
        sessions[:] = [window.session]
        qtbot.addWidget(window)
        backend.ready.emit(authorized)
        backend.set_state(authorized=authorized)
        backend.queue_changed.emit({"position": -1, "items": []})
        return window

    return start


def play(backend, **changes):
    """Report that the second of three songs is playing."""
    backend.queue_changed.emit({"position": 1, "items": [
        make_item(1), make_item(2), make_item(3, catalogId="")]})
    backend.set_state(**{
        "playback": 2, "item": make_item(2), "position": 65, "repeat": 2,
        **changes})


def restored(backend):
    """Return the arguments of the restore commands."""
    return [command[1:] for command in backend.commands
            if command[0] == "restore"]


SONGS = (("i.1", "i.2", "i.3"), ("1", "2", "i.3"))


@pytest.mark.parametrize(("playback", "playing"), [(2, True), (3, False)])
def test_close_and_start(backend, start, playback, playing):
    """The queue goes on, or waits if it was paused."""
    window = start()
    assert not restored(backend)
    play(backend, playback=playback)
    window.close()
    start()
    assert restored(backend) == [(*SONGS, 1, 65, playing)]
    assert ("repeat", 2) in backend.commands


def test_opens_the_queue(backend, start):
    """The program starts in the queue, if there is one to restore."""
    window = start()
    assert window.section == "recent"
    play(backend)
    window.close()
    window = start()
    assert window.section == "queue"
    assert window.sidebar.currentItem().text() == "Queue"
    assert window.message.text() == "Loading the queue…"
    items = [make_item(number) for number in (1, 2, 3)]
    backend.queue_changed.emit({"position": -1, "items": items})
    assert window.message.isHidden()
    backend.queue_changed.emit({"position": 1, "items": items})
    assert window.list.selected_rows() == [1]
    # The user can go to another section, and nothing goes back.
    window.go_to_section("songs")
    backend.queue_changed.emit({"position": 2, "items": items})
    assert window.section == "songs"
    window.session.set_options(False, True)
    window.close()
    assert start().section == "recent"


def test_queue_that_cannot_be_restored(backend, start):
    """The queue does not seem to be loading forever."""
    window = start()
    play(backend)
    window.close()
    window = start()
    backend.failed.emit("Something else")
    assert window.message.text() == "Loading the queue…"
    backend.restored.emit({"missing": [], "error": ""})
    assert window.message.text() == "The queue is empty."


@pytest.fixture
def restoring(backend, start):
    """Return the window of a program that is restoring three songs."""
    window = start()
    play(backend)
    window.close()
    return start()


def saved_ids():
    """Return the songs, the position and the time that are in the file."""
    session = load_session()
    return ([song_id for song_id, _catalog_id in session["songs"]],
            session["position"], session["time"], session["playing"])


ALL = (["i.1", "i.2", "i.3"], 1, 65, True)


@pytest.mark.parametrize("arrived", [0, 1, 2])
def test_close_while_restoring(backend, restoring, arrived):
    """The songs that have not arrived yet are saved again."""
    for count in range(1, arrived + 1):
        backend.queue_changed.emit({"position": -1, "items": [
            make_item(number, id=str(number), catalogId="")
            for number in range(1, count + 1)]})
        restoring.session.save()
    restoring.close()
    ids, *rest = saved_ids()
    assert ids == [*map(str, range(1, arrived + 1)), *ALL[0][arrived:]]
    assert tuple(rest) == ALL[1:]


def test_missing_songs_are_kept(backend, restoring, start):
    """Those that Apple does not give go back to their places."""
    backend.queue_changed.emit({"position": 0, "items": [make_item(2)]})
    backend.restored.emit({"missing": [0, 2], "error": "Timeout"})
    assert "2 songs of the queue could not be loaded" in (
        restoring.message.text())
    backend.set_state(playback=2, item=make_item(2), position=80)
    backend.queue_changed.emit(
        {"position": 1, "items": [make_item(2), make_item(4)]})
    backend.set_state(playback=2, item=make_item(4), position=5)
    restoring.close()
    assert saved_ids() == (["i.1", "i.2", "i.3", "i.4"], 3, 5, True)
    backend.commands.clear()
    start()
    assert restored(backend)[0][0] == ("i.1", "i.2", "i.3", "i.4")


def test_missing_current_song(backend, restoring):
    """Its place is kept until the user plays another one."""
    backend.queue_changed.emit({"position": 0, "items": [make_item(1)]})
    backend.restored.emit({"missing": [1, 2], "error": "Timeout"})
    backend.set_state(item=make_item(1))
    restoring.session.save()
    assert saved_ids() == ALL
    backend.set_state(playback=2, item=make_item(1), position=3)
    restoring.session.save()
    assert saved_ids() == (ALL[0], 0, 3, True)


def test_missing_songs_of_a_removed_queue(backend, restoring):
    """If the user clears the queue, they are not wanted either."""
    backend.queue_changed.emit({"position": 0, "items": [make_item(1)]})
    backend.restored.emit({"missing": [1, 2], "error": "Timeout"})
    backend.queue_changed.emit({"position": -1, "items": []})
    assert restoring.message.text() == "The queue is empty."
    backend.queue_changed.emit({"position": 0, "items": [make_item(7)]})
    assert restoring.message.isHidden()
    restoring.close()
    assert saved_ids()[0] == ["i.7"]


def test_unknown_songs_are_forgotten(backend, restoring):
    """What Apple does not have is not saved again."""
    backend.queue_changed.emit({"position": 0, "items": [make_item(2)]})
    backend.restored.emit({"missing": [], "error": ""})
    backend.set_state(playback=2, item=make_item(2), position=66)
    restoring.close()
    assert saved_ids() == (["i.2"], 0, 66, True)


def pairs(text):
    """Return songs whose identifiers are some letters."""
    return [(letter, letter.upper()) for letter in text]


@pytest.mark.parametrize(("queue", "missing", "expected"), [
    ("ab", [], "ab"), ("ab", [2, 3], "abcd"), ("cd", [0, 1], "abcd"),
    ("ad", [1, 2], "abcd"), ("", [0, 1, 2, 3], "abcd"),
    # The user has moved some songs, and added or removed others.
    ("da", [1, 2], "dabc"), ("xady", [1, 2], "xabcdy"), ("d", [1, 2], "bcd"),
    ("x", [0, 1, 2, 3], "abcdx"), ("abcd", [1, 2], "abcd"),
    # The version of the catalog of a song.
    ("Ad", [1, 2], "Abcd")])
def test_merge_songs(queue, missing, expected):
    """Each missing song goes after the one that it had before."""
    merged = merge_songs(pairs(queue), pairs("abcd"), missing)
    assert "".join(song[0] for song, *_rows in merged) == expected
    assert [row for _song, row, _original in merged
            if row is not None] == [*range(len(queue))]


def test_merge_repeated_songs():
    """A song that is several times in the queue keeps all its places."""
    merged = merge_songs(pairs("aba"), pairs("abac"), [3])
    assert [rows for _song, *rows in merged] == [
        [0, 0], [1, 1], [2, 2], [None, 3]]


def test_without_resuming(backend, start):
    """The queue comes back at the same point, but does not play."""
    window = start()
    window.session.set_options(True, False)
    play(backend)
    window.close()
    start()
    assert restored(backend) == [(*SONGS, 1, 65, False)]


def test_without_saving(backend, start, session_path):
    """The queue is forgotten, also the one that was already saved."""
    window = start()
    play(backend)
    window.session.save()
    assert session_path.exists()
    window.session.set_options(False, True)
    assert not session_path.exists()
    window.close()
    assert not session_path.exists()
    window = start()
    assert not restored(backend)
    play(backend)
    window.session.set_options(True, True)
    assert load_session()


def test_page_loaded_again(backend, start):
    """The queue survives in the same run, whatever the options."""
    window = start()
    window.session.set_options(False, False)
    play(backend)
    backend.ready.emit(True)
    backend.set_state()
    assert restored(backend) == [(*SONGS, 1, 65, True)]


def test_lost_page(backend, start):
    """The queue comes back after a failure of the page."""
    window = start()
    window.go_to_section("queue")
    play(backend)
    backend.page_lost.emit()
    backend.set_state(playback=0, item=make_item(2), position=65)
    assert not restored(backend)
    window.session.save()
    assert saved_ids() == ALL
    for count in range(2):
        backend.ready.emit(True)
        backend.queue_changed.emit({"position": -1, "items": []})
        assert window.message.text() == "Loading the queue…"
        backend.set_state()
        assert restored(backend)[count:] == [(*SONGS, 1, 65, True)]
        # It fails again before it has finished.
        backend.queue_changed.emit({"position": -1, "items": [make_item(1)]})
        backend.page_lost.emit()


def test_trouble(backend, start):
    """The user knows that there is no player, until there is one."""
    window = start()
    assert window.trouble.isHidden()
    backend.page_lost.emit()
    backend.trouble.emit("It has stopped")
    assert not window.trouble.isHidden() and not window.is_ready
    assert window.trouble.text() == "It has stopped"
    backend.ready.emit(True)
    assert window.trouble.isHidden() and window.is_ready


def test_empty_start_does_not_forget(backend, start, session_path):
    """Closing before the queue is restored keeps the saved one."""
    window = start()
    play(backend)
    window.close()
    saved = session_path.read_text()
    start().close()
    assert session_path.read_text() == saved


def test_cleared_queue(backend, start):
    """A queue that the user has cleared does not come back."""
    window = start()
    play(backend)
    window.session.save()
    backend.queue_changed.emit({"position": -1, "items": []})
    window.close()
    assert load_session() is None
    start()
    assert not restored(backend)


def test_waits_for_the_account(backend, start):
    """The songs of the library need the user to be signed in."""
    window = start()
    play(backend)
    window.close()
    window = start(authorized=False)
    assert not restored(backend)
    assert window.message.text() == "Sign in to get your queue back."
    backend.set_state(authorized=True)
    assert window.message.text() == "Loading the queue…"
    assert len(restored(backend)) == 1
    backend.set_state(authorized=True)
    assert len(restored(backend)) == 1


def test_another_queue_without_the_account(backend, start):
    """The previous queue does not come back if there has been another."""
    window = start()
    play(backend)
    window.close()
    window = start(authorized=False)
    backend.queue_changed.emit({"position": 0, "items": [make_item(4)]})
    backend.set_state(authorized=False)
    backend.queue_changed.emit({"position": -1, "items": []})
    assert window.message.text() == "The queue is empty."
    backend.set_state(authorized=True)
    assert window.message.text() == "The queue is empty."
    assert not restored(backend)


@pytest.mark.parametrize("text", [
    "", "[]", "{}", json.dumps({"songs": [{"id": 1}]})])
def test_damaged_file(session_path, text):
    """A file that cannot be read is ignored."""
    session_path.write_text(text)
    assert load_session() is None

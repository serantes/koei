"""Tests of the queue that is kept between sessions."""

import json

import pytest
from conftest import make_item

from koei.main_window import MainWindow
from koei.session import load_session


@pytest.fixture
def start(qtbot, backend):
    """Return a function that starts the program with an empty player."""
    sessions = []

    def start(authorized=True):
        # The previous program has ended, but it shares the fake player.
        for session in sessions:
            backend.ready.disconnect(session._on_ready)
            backend.state_changed.disconnect(session._on_state)
            backend.queue_changed.disconnect(session._on_queue)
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
    backend.failed.emit("NOT_FOUND")
    assert window.message.text() == "The queue is empty."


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
    start(authorized=False)
    assert not restored(backend)
    backend.set_state(authorized=True)
    assert len(restored(backend)) == 1
    backend.set_state(authorized=True)
    assert len(restored(backend)) == 1


@pytest.mark.parametrize("text", [
    "", "[]", "{}", json.dumps({"songs": [{"id": 1}]})])
def test_damaged_file(session_path, text):
    """A file that cannot be read is ignored."""
    session_path.write_text(text)
    assert load_session() is None

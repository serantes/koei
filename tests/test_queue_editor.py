"""Tests of the changes to the queue."""

import pytest
from conftest import make_item
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QDropEvent

from koei.main_window import QUEUE_SECTION, MainWindow
from koei.queue_editor import album_rows, moved

ALBUMS = "AABBC"


@pytest.fixture
def window(qtbot, backend):
    """Return a window with five songs of three albums in the queue."""
    window = MainWindow(backend)
    qtbot.addWidget(window)
    backend.ready.emit(True)
    show_queue(backend, range(5))
    backend.set_state(playback=2, item=make_item(1, type="song"))
    window.go_to_section(QUEUE_SECTION)
    backend.commands.clear()
    return window


def show_queue(backend, order, position=1):
    """Report a queue."""
    backend.queue_changed.emit({"position": position, "items": [
        make_item(number, type="song", album=ALBUMS[number])
        for number in order]})


def run(window, text):
    """Run an action and return the order that it asks for."""
    window.backend.commands.clear()
    action = next(action for action in window.queue_editor.actions
                  if action and action.text() == text)
    assert action.isEnabled()
    action.trigger()
    if not window.backend.commands:
        return None
    (name, expected, order), = window.backend.commands
    assert name == "arrange"
    assert expected == [item["id"] for item in window.model.items]
    return order


def test_helpers():
    """Rows are grouped by album, and moved together."""
    items = [make_item(0, album=album) for album in ("A", "A", "", "", "A")]
    assert album_rows(items, 1) == [0, 1]
    assert album_rows(items, 2) == [2]
    assert album_rows(items, 4) == [4]
    assert moved(5, [0, 3], 2) == [1, 0, 3, 2, 4]
    assert moved(3, [1], 1) == [0, 1, 2]


@pytest.mark.parametrize(("rows", "text", "order"), [
    ([2], "Move songs up", [0, 2, 1, 3, 4]),
    ([1, 2], "Move songs down", [0, 3, 1, 2, 4]),
    ([0], "Move songs up", None),
    ([4], "Move songs down", None),
    ([0, 4], "Remove songs", [1, 2, 3]),
    ([4], "Play next", [0, 1, 4, 2, 3]),
    ([0], "Play next", [1, 0, 2, 3, 4]),
    ([3], "Move album up", [2, 3, 0, 1, 4]),
    ([2], "Move album down", [0, 1, 4, 2, 3]),
    ([4], "Move album down", None),
    ([3], "Remove album", [0, 1, 4]),
])
def test_actions(window, rows, text, order):
    """Each action asks for the right order."""
    window.list.select_rows(rows)
    assert run(window, text) == order


def test_selection_follows_the_songs(window, backend):
    """The moved songs stay selected, to go on moving them."""
    window.list.select_rows([2])
    window.queue_editor._select_album()
    assert window.list.selected_rows() == [2, 3]
    show_queue(backend, run(window, "Move songs down"))
    assert window.list.selected_rows() == [3, 4]


def test_position_keeps_the_selection(window, backend):
    """The next song does not disturb the list."""
    window.list.select_rows([3])
    show_queue(backend, range(5), position=2)
    assert window.list.selected_rows() == [3]
    assert window.delegate.current_row == 2


def test_current_song(window, backend):
    """Only the row that is playing is highlighted, even if it is repeated."""
    show_queue(backend, [1, 0, 1], position=2)

    def current():
        return [window.delegate.is_current(window.model.index(row))
                for row in range(window.model.rowCount())]

    assert current() == [False, False, True]
    backend.set_state(playback=4)
    assert not any(current())
    backend.set_state(playback=2, item=make_item(1, type="song"))
    window.go_to_section("songs")
    backend.reply([make_item(0), make_item(1)])
    assert current() == [False, True]


def test_only_in_the_queue(window, backend):
    """Other lists cannot be changed."""
    window.go_to_section("songs")
    backend.reply([make_item(0), make_item(1)])
    window.list.select_rows([0])
    assert not any(action.isEnabled()
                   for action in window.queue_editor.actions if action)
    flags = window.model.flags(window.model.index(0))
    assert not flags & Qt.ItemFlag.ItemIsDragEnabled


@pytest.mark.parametrize(("row", "offset", "order"), [
    (3, -10, [1, 2, 0, 3, 4]), (3, 10, [1, 2, 3, 0, 4]),
    (None, 0, [1, 2, 3, 4, 0])])
def test_drop(window, monkeypatch, row, offset, order):
    """Dragged songs go before or after the one under the pointer."""
    window.show()
    view = window.list
    view.select_rows([0])
    point = (view.visualRect(window.model.index(row)).center()
             if row is not None else view.viewport().rect().bottomLeft())
    data = window.model.mimeData([])
    event = QDropEvent(
        QPointF(point.x(), point.y() + offset), Qt.DropAction.MoveAction,
        data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
        QEvent.Type.Drop)
    monkeypatch.setattr(QDropEvent, "source", lambda _event: view)
    view.dropEvent(event)
    assert window.backend.commands[-1][2] == order
    assert window.model.rowCount() == 5


def test_delete_key(qtbot, window):
    """The Delete key removes the selected songs."""
    window.show()
    window.activateWindow()
    window.list.setFocus()
    qtbot.waitUntil(window.list.hasFocus)
    window.list.select_rows([1])
    qtbot.keyClick(window.list, Qt.Key.Key_Delete)
    assert window.backend.commands[-1][2] == [0, 2, 3, 4]

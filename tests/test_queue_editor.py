"""Tests of the changes to the queue."""

import pytest
from conftest import make_item
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QColor, QDropEvent, QPalette
from PySide6.QtWidgets import QMenu

from koei.main_window import QUEUE_SECTION, MainWindow
from koei.queue_editor import album_rows, moved
from koei.widgets import CURRENT_COLOURS, ItemDelegate, current_colour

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


@pytest.mark.parametrize(("songs", "rows"), [
    # In the catalog, another picture is another album.
    (["1 Queen a 1.16", "2 Queen a 1.17", "3 ABBA b 1.18"], [0, 1]),
    (["1 Queen a 1.17", "2 Queen b 1.1"], [0]),
    # In the library, an album can have several pictures.
    (["i.1 Queen a 1.17", "i.2 ABBA b 1.1"], [0]),
    (["i.1 Queen a 1.1", "i.2 ABBA b 1.1"], [0]),
    (["i.1 Queen a 1.2", "i.2 Queen b 1.3", "i.3 Queen a 1.1"], [0, 1, 2]),
    (["i.1 Queen a 1.9", "i.2 ABBA b 2.1", "3 Blur c 2.2"], [0, 1, 2]),
    (["i.1 Queen a 1.1", "i.2 ABBA b 0.2", "i.3 Blur c 0.0"], [0, 1, 2]),
])
def test_albums_with_the_same_name(songs, rows):
    """They are not taken for a single one."""
    items = []
    for song in songs:
        song_id, artist, artwork, numbers = song.split()
        disc, track = map(int, numbers.split("."))
        items.append(make_item(
            0, id=song_id, album="Greatest Hits", artist=artist,
            artwork=artwork, disc=disc, track=track))
    for row in rows:
        assert album_rows(items, row) == rows


@pytest.mark.parametrize(("rows", "text", "order"), [
    ([2], "Move songs up", [0, 2, 1, 3, 4]),
    ([1, 2], "Move songs down", [0, 3, 1, 2, 4]),
    ([0], "Move songs up", None),
    ([4], "Move songs down", None),
    ([0, 4], "Remove songs", [1, 2, 3]),
    ([4], "Play next", [0, 1, 4, 2, 3]),
    ([0], "Play next", [1, 0, 2, 3, 4]),
    ([0, 3], "Play next", [1, 0, 3, 2, 4]),
    ([3], "Move album up", [2, 3, 0, 1, 4]),
    ([2], "Move album down", [0, 1, 4, 2, 3]),
    ([4], "Move album down", None),
    ([3], "Remove album", [0, 1, 4]),
])
def test_actions(window, rows, text, order):
    """Each action asks for the right order."""
    window.list.select_rows(rows)
    assert run(window, text) == order


@pytest.mark.parametrize(("rows", "order", "target"), [
    ([3], None, 3), ([2, 3], None, 2), ([2, 4], [0, 1, 2, 4, 3], 2),
    ([0, 3], [1, 0, 3, 2, 4], 1), ([1, 4], [0, 1, 4, 2, 3], 1)])
def test_play_now(window, backend, rows, order, target):
    """The selected songs are joined, if they are not, and then played."""
    ids = [item["id"] for item in window.model.items]
    window.list.select_rows(rows)
    queue_menu(window)["Play now"].trigger()
    expected = [("jump", target)]
    if order:
        expected.insert(0, ("arrange", ids, order))
        show_queue(backend, order)
        assert len(window.list.selected_rows()) == len(rows)
        assert window.list.selected_rows()[0] == target
    assert backend.commands == expected


def test_undo(qtbot, window, backend):
    """It can be done from any list, but not while writing."""
    undo, redo = window.queue_editor.undo_action, \
        window.queue_editor.redo_action
    assert not undo.isEnabled() and not redo.isEnabled()
    backend.set_state(canUndo=True, canRedo=True)
    window.show()
    window.activateWindow()
    window.go_to_section("albums")
    window.list.setFocus()
    qtbot.waitUntil(window.list.hasFocus)
    qtbot.keyClick(
        window.list, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert backend.commands == [("undo",)]
    assert "undone" in window.statusBar().currentMessage()
    redo.trigger()
    assert backend.commands[1:] == [("redo",)]
    window.search.setFocus()
    qtbot.keyClicks(window.search, "ab")
    qtbot.keyClick(
        window.search, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert not window.search.text() and len(backend.commands) == 2


def test_undo_what_is_being_added(window, backend):
    """It is not added, and the previous changes stay."""
    undo = window.queue_editor.undo_action
    albums = [make_item(number, type="albums", href=f"/v1/x/{number}")
              for number in (1, 2)]
    for album in albums:
        window.adder.add([album])
    first, second = (request[2] for request in backend.requests[-2:])
    undo.trigger()
    assert not backend.commands and undo.isEnabled()
    second({"items": [make_item(2)], "next": ""})
    first({"items": [make_item(1)], "next": ""})
    assert backend.commands == [("enqueue", ["i.1"], ["1"], "end")]
    assert not undo.isEnabled()


def test_select_several_rows(window):
    """They are selected at once, since each change updates the actions."""
    changes = []
    window.list.selectionModel().selectionChanged.connect(
        lambda *_ranges: changes.append(window.list.selected_rows()))
    window.list.select_rows([0, 1, 3, 4])
    # The previous selection is removed first.
    assert changes == [[], [0, 1, 3, 4]]
    assert window.list.currentIndex().row() == 0
    window.list.select_rows([])
    assert changes[2:] == [[]]
    assert not window.list.currentIndex().isValid()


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


def queue_menu(window):
    """Open the Queue menu of the bar and return its enabled actions."""
    menu = next(action.menu() for action in window.menuBar().actions()
                if action.text() == "&Queue")
    menu.aboutToShow.emit()
    return {action.text(): action for action in menu.actions()
            if action.isEnabled() and not action.isSeparator()}


def test_menu_in_the_queue(window, backend):
    """The current song is selected at first, so the menu can be used."""
    assert window.list.selected_rows() == [1]
    assert {"Move songs up", "Remove songs", "Remove album",
            "Clear queue"} <= set(queue_menu(window))
    # Something is still selected after removing or adding songs.
    window.list.select_rows([4])
    show_queue(backend, run(window, "Remove songs"))
    assert window.list.selected_rows() == [3]
    show_queue(backend, range(5))
    assert window.list.selected_rows() == [3]
    assert "Remove songs" in queue_menu(window)


def test_menu_in_other_lists(window, backend):
    """The item of another list can be added, and the queue cleared."""
    window.go_to_section("songs")
    backend.reply([make_item(7), make_item(8)])
    assert set(queue_menu(window)) == {"Clear queue", "Save queue…"}
    window.list.setCurrentIndex(window.model.index(1))
    actions = queue_menu(window)
    assert list(actions) == [
        "Play now", "Replace queue", "Add to queue", "Play next",
        "Clear queue", "Save queue…"]
    actions["Replace queue"].trigger()
    assert backend.commands[-1] == ("replace", ["i.8"], ["8"])
    actions["Play now"].trigger()
    assert backend.commands[-1] == ("enqueue", ["i.8"], ["8"], "now")
    window.list.select_rows([0, 1])
    actions["Add to queue"].trigger()
    assert backend.commands[-1] == (
        "enqueue", ["i.7", "i.8"], ["7", "8"], "end")
    actions["Clear queue"].trigger()
    assert backend.commands[-1] == (
        "arrange", [f"i.{number}" for number in range(5)], [])


def test_menu_without_a_queue(window, backend):
    """Nothing can be done with an empty queue."""
    backend.queue_changed.emit({"position": -1, "items": []})
    assert not queue_menu(window)


@pytest.mark.parametrize(("text", "command", "options", "expected"), [
    ("Play now, oldest first", "enqueue", ("now",), ["i.1", "i.2"]),
    ("Play now, newest first", "enqueue", ("now",), ["i.2", "i.1"]),
    ("Replace queue, oldest first", "replace", (), ["i.1", "i.2"]),
    ("Replace queue, newest first", "replace", (), ["i.2", "i.1"]),
    ("Add to queue, oldest first", "enqueue", ("end",), ["i.1", "i.2"]),
    ("Add to queue, newest first", "enqueue", ("end",), ["i.2", "i.1"]),
    ("Play next, oldest first", "enqueue", ("following",), ["i.1", "i.2"]),
    ("Play next, newest first", "enqueue", ("following",), ["i.2", "i.1"])])
@pytest.mark.parametrize("in_bar", [True, False])
def test_order_of_an_artist(
        qtbot, window, backend, text, command, options, expected, in_bar):
    """Both menus let the user choose which albums of an artist go first."""
    window.go_to_section("artists")
    backend.reply([make_item(1, type="artists", href="/v1/x/artists/1")])
    if in_bar:
        window.list.setCurrentIndex(window.model.index(0))
        actions = {name: action for name, action in queue_menu(window).items()
                   if action.isVisible()}
        assert "Add to queue" not in actions
    else:
        menu = QMenu()
        qtbot.addWidget(menu)
        window.fill_item_menu(menu, window.model.items)
        actions = {action.text(): action for action in menu.actions()}
    assert list(actions)[:4] == [
        "Play now, oldest first", "Play now, newest first",
        "Replace queue, oldest first", "Replace queue, newest first"]
    backend.requests.clear()
    actions[text].trigger()
    backend.reply([
        make_item(number, type="albums", released=released,
                  href=f"/v1/x/albums/{number}")
        for number, released in ((1, "1993"), (2, "2020"))])
    for path, _params, reply in backend.requests[1:]:
        reply({"items": [make_item(int(path.split("/")[-2]))], "next": ""})
    assert backend.commands[-1] == (
        command, expected, [song[2:] for song in expected], *options)


def drawn_texts(window, monkeypatch):
    """Return the lines of text of the rows of the list."""
    drawn = []
    monkeypatch.setattr(ItemDelegate, "_draw_line", staticmethod(
        lambda _painter, _rect, text: drawn.append(text)))
    window.list.viewport().grab()
    return drawn


def test_year_of_the_albums(window, backend, monkeypatch):
    """The queue shows the year of the album, not that of the song."""
    backend.requests.clear()
    songs = [
        make_item(1, album="Hits", released="1975-10-31"),
        make_item(2, album="Hits", released="1980-06-30"),
        make_item(3, album="Long name " * 50),
        make_item(4, album="Own", catalogId="", released="2001-02-03"),
        make_item(5, album="Unknown")]
    backend.queue_changed.emit({"position": 0, "items": songs})
    path, params, _reply = backend.requests[-1]
    assert path.endswith("/songs") and params["ids"] == "1,3,5"
    # The queue changes before the reply arrives.
    backend.queue_changed.emit({"position": 1, "items": songs})
    assert len(backend.requests) == 1
    backend.reply([
        make_item(1, id="1", albumReleased="1981-10-26"),
        make_item(3, id="3", albumReleased="1999")])
    texts = drawn_texts(window, monkeypatch)
    assert "Artist · Hits (1981) · Track 01" in texts
    assert "Artist · Hits (1981) · Track 02" in texts
    assert any(text.endswith("… (1999) · Track 03") for text in texts)
    assert "Artist · Own (2001) · Track 04" in texts
    assert "Artist · Unknown · Track 05" in texts
    backend.queue_changed.emit({"position": 2, "items": songs})
    assert len(backend.requests) == 1
    window.go_to_section("songs")
    backend.reply(songs[:1])
    assert "Artist · Hits · Track 01" in drawn_texts(window, monkeypatch)


def test_year_is_asked_for_again_after_an_error(window, backend):
    """A failed request is repeated when the queue changes."""
    backend.requests.clear()
    queue = {"position": 0, "items": [make_item(1, album="Hits")]}
    backend.queue_changed.emit(queue)
    backend.requests[-1][2]({"error": "Timeout"})
    backend.queue_changed.emit(queue)
    assert len(backend.requests) == 2


@pytest.mark.parametrize(("selection", "expected"), [
    ("#3daee9", 1), ("#f67400", 0), ("#27ae60", 1), ("#808080", 0)])
def test_colour_of_the_current_song(selection, expected):
    """It is not like that of the selection, whatever the theme."""
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Highlight, QColor(selection))
    assert current_colour(palette) == CURRENT_COLOURS[expected]


def test_current_song_is_visible(qtbot, window, backend):
    """The list goes to the current song when it changes, and not before."""
    songs = [make_item(number, type="song") for number in range(100)]
    view = window.list

    def play(position, items=songs):
        backend.queue_changed.emit({"position": position, "items": items})

    window.show()
    window.go_to_section("songs")
    play(60)
    window.go_to_section(QUEUE_SECTION)
    assert view.is_row_visible(60)
    # The next song can already be seen, so nothing moves.
    place = view.verticalScrollBar().value()
    play(61)
    assert view.verticalScrollBar().value() == place
    play(5)
    assert view.is_row_visible(5)
    # The user looks at other songs, and some are added at the end.
    view.scrollToBottom()
    play(5, [*songs, make_item(100, type="song")])
    assert not view.is_row_visible(5)
    play(6, [*songs, make_item(100, type="song")])
    assert view.is_row_visible(6)
    # Many songs are added before the current one, which could be seen.
    play(56, [*songs[50:], *songs])
    assert view.is_row_visible(56)
    # It changes while the window is hidden.
    window.hide()
    play(90)
    window.show()
    qtbot.wait(50)
    assert view.is_row_visible(90)

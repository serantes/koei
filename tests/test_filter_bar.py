"""Tests of the filter of the lists."""

import pytest
from conftest import make_item
from PySide6.QtCore import QModelIndex

from koei.filter_bar import (
    GLOB_PATTERN,
    PLAIN_TEXT,
    REGULAR_EXPRESSION,
    FilterBar,
    matches_item,
    text_filter,
)
from koei.main_window import QUEUE_SECTION, SAVED_SECTION, MainWindow

TITLES = ["Luna", "Sol", "Canción de luna", "Mar", "LUNA"]


@pytest.fixture
def window(qtbot, backend):
    """Return a window that shows a queue with five songs."""
    window = MainWindow(backend)
    qtbot.addWidget(window)
    backend.ready.emit(True)
    show_queue(backend, range(5))
    backend.set_state()
    window.go_to_section(QUEUE_SECTION)
    window.show()
    backend.commands.clear()
    return window


def show_queue(backend, order, position=1):
    """Report a queue."""
    backend.queue_changed.emit({"position": position, "items": [
        make_item(number, title=TITLES[number]) for number in order]})


@pytest.mark.parametrize(("text", "mode", "match_case", "found"), [
    ("cancion", PLAIN_TEXT, False, True),
    ("cancion", PLAIN_TEXT, True, False),
    ("Canción", PLAIN_TEXT, True, True),
    ("c*n", PLAIN_TEXT, False, False),
    ("rosal", PLAIN_TEXT, False, True),
    ("discos", PLAIN_TEXT, False, True),
    ("luna", GLOB_PATTERN, False, True),
    ("luna*", GLOB_PATTERN, False, False),
    ("*luna", GLOB_PATTERN, False, True),
    ("canci?n*", GLOB_PATTERN, False, True),
    ("canci?n*", GLOB_PATTERN, True, False),
    ("^luna", REGULAR_EXPRESSION, False, False),
    (r"\bluna$", REGULAR_EXPRESSION, False, True),
    (r"^\S+$", REGULAR_EXPRESSION, True, True),
])
def test_text_filter(text, mode, match_case, found):
    """Each mode looks for the text in its own way, in every field."""
    song = make_item(
        1, title="Canción de luna", artist="ROSALÍA", album="Los discos")
    assert matches_item(text_filter(text, mode, match_case), song) == found


def test_korean_syllable():
    """A syllable is one character."""
    assert text_filter("??", GLOB_PATTERN, False)("한국")


def test_options_are_remembered(qtbot, settings):
    """The mode and the case are those of the last time."""
    bar = FilterBar(settings)
    qtbot.addWidget(bar)
    assert bar.mode.currentText() == "Glob Pattern"
    assert bar.case_button.toolTip() == "Match case"
    bar.mode.setCurrentIndex(bar.mode.findData(REGULAR_EXPRESSION))
    bar.case_button.click()
    other = FilterBar(settings)
    qtbot.addWidget(other)
    assert other.mode.currentData() == REGULAR_EXPRESSION
    assert other.case_button.isChecked()


@pytest.mark.parametrize("section", [
    "artists", "albums", "songs", "playlists", "recent", "history",
    QUEUE_SECTION, SAVED_SECTION])
def test_every_section_has_it(window, section):
    """The filter starts empty in each section."""
    window.filter_bar.field.setText("sol")
    window.go_to_section(section)
    assert window.filter_bar.isVisible()
    assert not window.filter_bar.field.text() and not window.list.accept


def rows(first, count=100, **changes):
    """Return a page of a list."""
    return [make_item(number, **changes)
            for number in range(first, first + count)]


def test_pages_are_loaded(window, backend):
    """The items that have not been requested yet are also found."""
    window.go_to_section("songs")
    path = "/v1/me/library/songs"
    backend.reply(rows(0), f"{path}?offset=100")
    count = len(backend.requests)
    window.filter_bar.field.setText("wanted")
    assert len(backend.requests) == count + 1
    assert window.message.text() == "Loading…"
    backend.reply(rows(100), f"{path}?offset=200")
    assert len(backend.requests) == count + 2
    backend.reply([*rows(200, 5), make_item(300, title="Wanted")])
    assert window.list.visible_rows() == [205]
    assert not window.message.isVisible()
    assert len(backend.requests) == count + 2


def test_only_the_needed_pages(window, backend):
    """Nothing else is requested once the list is full."""
    window.go_to_section("songs")
    count = len(backend.requests)
    window.filter_bar.field.setText("song")
    backend.reply(rows(0), "/v1/me/library/songs?offset=100")
    assert len(backend.requests) == count
    assert len(window.list.visible_rows()) == 100


def test_search_results_are_limited(window, backend):
    """A filter without matches does not go through a whole catalog."""
    window.search_type.setCurrentIndex(window.search_type.findData("songs"))
    window.search.setText("song")
    window._search()
    window.filter_bar.field.setText("nothing")
    count = len(backend.requests)
    for page in range(5):
        backend.reply(rows(page * 100), "/v1/catalog/es/search?offset=1")
    assert len(backend.requests) == count + 4
    assert "Nothing matches" in window.message.text()


def test_opened_album(window, backend):
    """An album is not filtered, and the list is when going back to it."""
    window.go_to_section("albums")
    albums = [make_item(
        number, type="library-albums", title=title, href=f"/v1/x/{number}")
        for number, title in enumerate(TITLES)]
    backend.reply(albums)
    window.filter_bar.field.setText("sol")
    window._activate(window.model.index(1))
    backend.reply(rows(0, 3))
    assert window.list.visible_rows() == [0, 1, 2]
    window.go_back()
    assert window.filter_bar.field.text() == "sol"
    assert window.list.visible_rows() == window.list.selected_rows() == [1]


@pytest.fixture
def saved(window):
    """Return the page of the saved queues, with some of them."""
    page = window.saved_queues
    top = QModelIndex()
    rock = page.model.add_folder(top, "Rock")
    old = page.model.add_folder(rock, "Old")
    page.model.save_queue(old, "Deep", rows(0, 2))
    page.model.save_queue(rock, "Live", rows(0, 2))
    page.model.save_queue(top, "Mix", rows(0, 2))
    window.go_to_section(SAVED_SECTION)
    return page


def shown(page, folder=None):
    """Return the names that the tree does not hide."""
    names = []
    for index in page.model.children(folder or QModelIndex()):
        if not page.tree.is_hidden(index):
            names += [index.data(), *(
                shown(page, index) if page.model.is_folder(index) else [])]
    return names


def test_saved_queues(window, saved):
    """The folders of what is found are shown, and opened for a while."""
    rock = saved.model.find(QModelIndex(), "Rock", True)
    saved.tree.collapse(rock)
    saved._select(saved.model.find(QModelIndex(), "Mix", False))
    field = window.filter_bar.field
    field.setText("deep")
    assert shown(saved) == ["Rock", "Old", "Deep"]
    assert saved.tree.isExpanded(rock)
    # What is not seen cannot be deleted.
    assert not saved.delete_action.isEnabled()
    field.setText("rock")
    assert shown(saved) == ["Rock", "Old", "Deep", "Live"]
    field.setText("nothing")
    assert "Nothing matches" in window.message.text()
    field.clear()
    assert shown(saved) == ["Rock", "Old", "Deep", "Live", "Mix"]
    assert not saved.tree.isExpanded(rock)
    assert not window.message.isVisible()


def test_new_saved_queue_is_shown(window, saved):
    """The filter is removed if it hides what has just been saved."""
    window.filter_bar.field.setText("deep")
    saved._select(saved.model.save_queue(QModelIndex(), "New", rows(0, 1)))
    assert not window.filter_bar.field.text()
    assert "New" in shown(saved)
    assert saved._selected().data() == "New"


def test_opened_saved_queue(window, saved):
    """The songs of a saved queue are not filtered as the tree was."""
    window.filter_bar.field.setText("mix")
    saved._activate(saved.model.find(QModelIndex(), "Mix", False))
    assert window.list.visible_rows() == [0, 1]
    window.go_back()
    assert shown(saved) == ["Mix"]


def test_messages(window):
    """The user knows why nothing is filtered or found."""
    field = window.filter_bar.field
    field.setText("nothing")
    assert window.list.visible_rows() == []
    assert "Nothing matches" in window.message.text()
    window.filter_bar.mode.setCurrentIndex(2)
    field.setText("(")
    assert "not valid" in window.message.text()
    assert len(window.list.visible_rows()) == 5
    field.clear()
    assert not window.message.isVisible()


def test_filter_follows_the_queue(window, backend):
    """The songs keep their position, and the new ones are filtered."""
    window.filter_bar.field.setText("luna")
    assert window.list.visible_rows() == [0, 2, 4]
    window._activate(window.model.index(2))
    assert backend.commands[-1] == ("jump", 2)
    show_queue(backend, [1, 0, 3, 2])
    assert window.list.visible_rows() == [1, 3]


def test_hidden_songs_are_not_removed(window, backend):
    """Selecting everything only affects the songs that are seen."""
    window.filter_bar.field.setText("luna")
    window.list.selectAll()
    window.queue_editor._remove_songs()
    assert backend.commands[-1][2] == [1, 3]
    window.filter_bar.field.clear()
    assert window.list.selected_rows() == [0, 2, 4]


def test_move_past_hidden_songs(window, backend):
    """A song moves to the other side of the next one that is seen."""
    window.filter_bar.field.setText("luna")
    window.list.select_rows([2])
    window.queue_editor._move_songs(1)
    assert backend.commands[-1][2] == [0, 1, 3, 4, 2]
    show_queue(backend, backend.commands[-1][2])
    assert window.list.selected_rows() == [4]
    window.queue_editor._move_songs(-1)
    assert backend.commands[-1][2] == [0, 1, 2, 4, 3]


def test_a_visible_song_is_selected_after_removing(window, backend):
    """The selection does not go to a hidden song."""
    window.filter_bar.field.setText("luna")
    window.list.select_rows([0])
    window.queue_editor._remove_songs()
    show_queue(backend, backend.commands[-1][2], position=0)
    assert window.list.selected_rows() == [1]

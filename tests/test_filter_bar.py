"""Tests of the filter of the queue."""

import pytest
from conftest import make_item

from koei.filter_bar import (
    GLOB_PATTERN,
    PLAIN_TEXT,
    REGULAR_EXPRESSION,
    FilterBar,
    song_filter,
)
from koei.main_window import QUEUE_SECTION, MainWindow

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
def test_song_filter(text, mode, match_case, found):
    """Each mode looks for the text in its own way, in every field."""
    song = make_item(
        1, title="Canción de luna", artist="ROSALÍA", album="Los discos")
    assert song_filter(text, mode, match_case)(song) == found


def test_korean_syllable():
    """A syllable is one character."""
    song = make_item(1, title="한국")
    assert song_filter("??", GLOB_PATTERN, False)(song)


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


def test_only_in_the_queue(window):
    """The other sections have neither the bar nor hidden songs."""
    assert window.filter_bar.isVisible()
    window.filter_bar.field.setText("sol")
    window.go_to_section("history")
    assert not window.filter_bar.isVisible()
    window.model.set_items([make_item(number) for number in range(5)])
    assert window.list.visible_rows() == [0, 1, 2, 3, 4]
    window.go_to_section(QUEUE_SECTION)
    assert window.list.visible_rows() == [1]


def test_messages(window):
    """The user knows why nothing is filtered or found."""
    field = window.filter_bar.field
    field.setText("nothing")
    assert window.list.visible_rows() == []
    assert "No song" in window.message.text()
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

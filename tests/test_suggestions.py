"""Tests of the searches that are suggested while the user writes."""

import pytest
from conftest import FakeBackend
from PySide6.QtCore import Qt

from koei import suggestions
from koei.suggestions import Suggestions
from koei.widgets import SearchBox

Key = Qt.Key


@pytest.fixture
def backend():
    """Return a backend that records what it is asked for."""
    return FakeBackend()


@pytest.fixture
def box(qtbot, backend, monkeypatch):
    """Return a search field that has the focus and its suggestions."""
    monkeypatch.setattr(suggestions, "PAUSE_MS", 20)
    box = SearchBox()
    qtbot.addWidget(box)
    box.set_terms(["Previous"])
    box.suggestions = Suggestions(backend, box, lambda: box.is_wanted, box)
    box.is_wanted = True
    box.searches = []
    for signal in (box.lineEdit().submitted, box.suggestions.chosen):
        signal.connect(lambda: box.searches.append(box.currentText()))
    box.resize(300, box.sizeHint().height())
    box.show()
    box.activateWindow()
    box.setFocus()
    qtbot.waitUntil(box.hasFocus)
    yield box
    box.suggestions.dismiss()


def popup(box):
    """Return the list of suggestions."""
    return box.suggestions.completer.popup()


def texts(box):
    """Return the suggestions that are seen."""
    return box.suggestions.model.stringList() if popup(box).isVisible() else []


def write(qtbot, box, backend, text, terms=None):
    """Write something, and answer with some suggestions."""
    count = len(backend.suggestion_requests)
    qtbot.keyClicks(box, text)
    qtbot.waitUntil(lambda: len(backend.suggestion_requests) > count)
    if terms is not None:
        backend.suggestion_requests[-1][1]({"terms": terms})


def test_they_are_asked_for_when_the_keys_stop(qtbot, backend, box):
    """Not for each letter, and with two of them at least."""
    qtbot.keyClicks(box, "q")
    qtbot.wait(60)
    assert not backend.suggestion_requests
    write(qtbot, box, backend, "uee", ["queen", "Quee", "queensrÿche"])
    (term, _reply), = backend.suggestion_requests
    assert term == "quee"
    # What is already written is not a suggestion.
    assert texts(box) == ["queen", "queensrÿche"]
    assert box.currentText() == "quee" and box.hasFocus()


def test_choose_with_the_keys(qtbot, backend, box):
    """The field has the suggestion, which Enter searches for."""
    write(qtbot, box, backend, "qu", ["queen", "quevedo"])
    for key, text in ((Key.Key_Down, "queen"), (Key.Key_Down, "quevedo"),
                      (Key.Key_Down, "qu"), (Key.Key_Up, "quevedo")):
        qtbot.keyClick(popup(box), key)
        assert box.currentText() == text
    qtbot.keyClick(popup(box), Key.Key_Return)
    assert box.searches == ["quevedo"]
    assert len(backend.suggestion_requests) == 1


def test_choose_with_the_mouse(qtbot, backend, box):
    """A click searches for the suggestion."""
    write(qtbot, box, backend, "qu", ["queen", "quevedo"])
    index = box.suggestions.model.index(1)
    qtbot.mouseClick(popup(box).viewport(), Qt.MouseButton.LeftButton,
                     pos=popup(box).visualRect(index).center())
    assert box.searches == ["quevedo"] and not texts(box)


def test_go_on_writing(qtbot, backend, box):
    """The keys go to the field, and the list follows what it has."""
    write(qtbot, box, backend, "qu", ["queen", "quevedo"])
    count = len(backend.suggestion_requests)
    qtbot.keyClicks(popup(box), "e")
    assert box.currentText() == "que"
    qtbot.waitUntil(lambda: len(backend.suggestion_requests) > count)
    backend.suggestion_requests[-1][1]({"terms": ["que será"]})
    assert texts(box) == ["que será"]
    # Those of a text that has been written before are known.
    qtbot.keyClick(popup(box), Key.Key_Backspace)
    assert texts(box) == ["queen", "quevedo"]
    assert len(backend.suggestion_requests) == count + 1
    qtbot.keyClick(popup(box), Key.Key_Return)
    assert box.searches == ["qu"]
    qtbot.keyClick(popup(box), Key.Key_Escape)
    assert not texts(box) and box.currentText() == "qu"


def test_without_suggestions(qtbot, backend, box):
    """The previous ones are hidden, and the errors are not shown."""
    write(qtbot, box, backend, "qu", ["queen"])
    write(qtbot, box, backend, "x", [])
    assert not texts(box)
    write(qtbot, box, backend, "y")
    backend.suggestion_requests[-1][1]({"error": "Timeout", "status": ""})
    assert not texts(box)
    write(qtbot, box, backend, "z", ["quxyz band"])
    assert texts(box) == ["quxyz band"]


def test_late_suggestions(qtbot, backend, box):
    """They are not shown if the user has searched, or is somewhere else."""
    write(qtbot, box, backend, "qu")
    first = backend.suggestion_requests[-1][1]
    write(qtbot, box, backend, "e", ["queen"])
    first({"terms": ["old"]})
    assert texts(box) == ["queen"]
    write(qtbot, box, backend, "e")
    box.suggestions.dismiss()
    backend.suggestion_requests[-1][1]({"terms": ["queen"]})
    assert not texts(box)
    write(qtbot, box, backend, "n")
    box.clearFocus()
    backend.suggestion_requests[-1][1]({"terms": ["queen"]})
    assert not texts(box)


def test_previous_searches(qtbot, backend, box):
    """Their list is not covered, and a text that is set asks for nothing."""
    box.setEditText("something")
    write(qtbot, box, backend, "qu")
    box.showPopup()
    backend.suggestion_requests[-1][1]({"terms": ["queen"]})
    assert not texts(box)
    box.hidePopup()
    assert len(backend.suggestion_requests) == 1


def test_when_they_are_not_wanted(qtbot, backend, box):
    """Apple has none for the library."""
    box.is_wanted = False
    qtbot.keyClicks(box, "queen")
    qtbot.wait(60)
    assert not backend.suggestion_requests


def test_too_many_requests(qtbot, backend, box):
    """No more are made for a while if Apple refuses them."""
    write(qtbot, box, backend, "qu")
    backend.suggestion_requests[-1][1]({"error": "Busy", "status": "429"})
    qtbot.keyClicks(box, "een")
    qtbot.wait(60)
    assert len(backend.suggestion_requests) == 1
    box.suggestions.rest_timer.stop()
    write(qtbot, box, backend, "s", ["queens"])
    assert len(backend.suggestion_requests) == 2

"""Tests of the saved queues and of their section."""

import json

import pytest
from conftest import make_item
from PySide6.QtCore import QLocale, QModelIndex, QPointF, Qt
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import QAbstractItemView, QInputDialog, QMessageBox

from koei import saved_queues_page
from koei.main_window import QUEUE_SECTION, SAVED_SECTION, MainWindow
from koei.saved_queues import SavedQueuesModel
from koei.saved_queues_page import SaveQueueDialog

ROOT = QModelIndex()
SONGS = [make_item(1, type="song"), make_item(2, catalogId="")]


def tree(model, folder=ROOT):
    """Return the names of the tree; the folders are pairs."""
    return [(index.data(), tree(model, index)) if model.is_folder(index)
            else index.data() for index in model.children(folder)]


@pytest.fixture
def no_language():
    """Leave Qt without a language, as in the build services."""
    QLocale.setDefault(QLocale.c())
    yield
    QLocale.setDefault(QLocale.system())


@pytest.fixture
def model(qapp):
    """Return a tree with two folders, one inside the other."""
    model = SavedQueuesModel()
    rock = model.add_folder(ROOT, "Rock")
    model.save_queue(model.add_folder(rock, "Old"), "Deep", SONGS)
    model.save_queue(ROOT, "Mix 10", SONGS)
    model.save_queue(ROOT, "mix 2", SONGS[:1])
    return model


@pytest.fixture
def window(qtbot, backend, model):
    """Return a window in the section of the saved queues."""
    window = MainWindow(backend)
    qtbot.addWidget(window)
    backend.ready.emit(True)
    backend.set_state()
    window.go_to_section(SAVED_SECTION)
    return window


@pytest.fixture
def answer(monkeypatch):
    """Return a function that sets what the user answers to the dialogs."""
    def answer(name="", button=QMessageBox.StandardButton.Yes):
        monkeypatch.setattr(
            QInputDialog, "getText", lambda *_, **__: (name, bool(name)))
        monkeypatch.setattr(QMessageBox, "question", lambda *_: button)
    return answer


def select(window, *path):
    """Select what has these names, from the top level down."""
    page = window.saved_queues
    index = ROOT
    for name in path:
        index = next(child for child in page.model.children(index)
                     if child.data() == name)
    page.tree.setCurrentIndex(index)
    return index


def test_order_and_file(model):
    """Folders go first, in alphabetical order, also in the next run."""
    expected = [("Rock", [("Old", ["Deep"])]), "mix 2", "Mix 10"]
    assert tree(model) == expected
    again = SavedQueuesModel()
    assert tree(again) == expected
    songs = again.songs(again.queues(ROOT)[0])
    assert [song["id"] for song in songs] == ["i.1", "i.2"]
    assert songs[0]["type"] == "songs"


def test_order_without_a_language(no_language, model):
    """The numbers of the names are compared in any case."""
    assert tree(model)[1:] == ["mix 2", "Mix 10"]


def test_save_again(model):
    """Saving with the same name replaces the queue."""
    index = model.save_queue(ROOT, "Mix 10", SONGS[:1])
    assert len(model.songs(index)) == 1
    assert tree(model)[1:] == ["mix 2", "Mix 10"]


def test_rename_and_move(model):
    """Names are not repeated in a folder, nor folders put in themselves."""
    rock, mix2, _mix10 = model.children(ROOT)
    old = model.children(rock)[0]
    assert model.rename(mix2, "Mix 10") is None
    assert not model.can_move(rock, old)
    assert not model.can_move(rock, rock)
    assert not model.can_move(rock, ROOT)
    assert not model.can_move(rock, mix2)
    assert model.rename(mix2, "Z").data() == "Z"
    model.move(model.find(ROOT, "Mix 10", False), old)
    assert model.move(old, ROOT).data() == "Old"
    assert tree(model) == [
        ("Old", ["Deep", "Mix 10"]), ("Rock", []), "Z"]
    model.save_queue(ROOT, "Deep", SONGS)
    assert model.move(model.find(ROOT, "Deep", False),
                      model.find(ROOT, "Old", True)) is None
    model.remove(model.find(ROOT, "Old", True))
    assert tree(SavedQueuesModel()) == [("Rock", []), "Deep", "Z"]
    assert len(model.songs_by_id) == 2


@pytest.mark.parametrize("text", [
    "", "[]", "{}", '{"items": [{"name": "a"}]}',
    json.dumps({"items": [{"name": "a", "songs": [{"id": "1"}]}]})])
def test_damaged_file(qapp, saved_queues_path, text):
    """A file that cannot be read is kept with another name."""
    saved_queues_path.write_text(text)
    model = SavedQueuesModel()
    assert not model.rowCount()
    model.add_folder(ROOT, "New")
    copy = saved_queues_path.with_name("saved_queues.json.damaged")
    assert copy.read_text() == text


def test_write_error(qtbot, model, tmp_path, monkeypatch):
    """The user is told if the file cannot be written."""
    (tmp_path / "file").touch()
    monkeypatch.setattr("koei.saved_queues.saved_queues_path",
                        lambda: tmp_path / "file" / "saved.json")
    with qtbot.waitSignal(model.save_failed):
        model.add_folder(ROOT, "New")


def test_save_button(window, backend, monkeypatch, answer):
    """The queue is saved in the chosen folder, if it has songs."""
    page = window.saved_queues
    button = window.save_queue_button
    assert not page.save_action.isEnabled()
    window.go_to_section(QUEUE_SECTION)
    backend.queue_changed.emit({"position": 0, "items": SONGS})
    assert not button.isHidden() and button.isEnabled()
    answer("Jazz")

    def run(dialog):
        assert not dialog.save_button.isEnabled()
        dialog.name.setText(" New ")
        dialog._add_folder()
        assert dialog.folder.currentText() == "Jazz"
        dialog.accept()
        return dialog.result()

    monkeypatch.setattr(SaveQueueDialog, "exec", run)
    button.click()
    assert tree(page.model)[0] == ("Jazz", ["New"])
    window.go_to_section("albums")
    assert button.isHidden()


def test_replace_question(window, answer):
    """A queue is only replaced if the user agrees."""
    dialog = SaveQueueDialog(window.saved_queues.model, ROOT, window)
    dialog.name.setText("Mix 10")
    answer(button=QMessageBox.StandardButton.No)
    dialog.accept()
    assert not dialog.result()
    answer()
    dialog.accept()
    assert dialog.result()


def test_play(window, backend):
    """A saved queue replaces the current one or is added to it."""
    page = window.saved_queues
    select(window, "Rock")
    assert not page.replace_action.isEnabled()
    assert not page.add_action.isEnabled()
    select(window, "Mix 10")
    page.replace_action.trigger()
    songs = (["i.1", "i.2"], ["1", "i.2"])
    assert backend.commands[-1] == ("replace", *songs)
    page.add_action.trigger()
    assert backend.commands[-1] == ("enqueue", *songs, "end")


def test_open_and_go_back(window, backend):
    """The songs of a saved queue are shown, and Back returns to the tree."""
    page = window.saved_queues
    assert window.list.isHidden() and not page.isHidden()
    page._activate(select(window, "Mix 10"))
    assert page.isHidden() and not window.list.isHidden()
    assert window.heading.full_text == "Mix 10"
    window._activate(window.model.index(0))
    assert backend.commands[-1] == ("enqueue", ["i.1"], ["1"], "end")
    assert window.focusWidget() is window.list
    window.go_back()
    assert window.list.isHidden() and not page.isHidden()
    # The keys go on from the same queue.
    assert window.focusWidget() is page.tree
    assert page._selected().data() == "Mix 10"
    assert not window.back_button.isEnabled()
    page._activate(select(window, "Mix 10"))
    window.go_to_section("albums")
    assert page.isHidden() and not window.list.isHidden()


def test_manage(window, answer):
    """The actions create, rename, move and delete."""
    page = window.saved_queues
    select(window, "mix 2")
    answer("Rock")
    page.rename_action.trigger()
    assert tree(page.model)[1:] == ["Mix 10", "Rock"]
    page.move_menu.aboutToShow.emit()
    names = [action.text() for action in page.move_menu.actions()]
    assert names == ["Rock", "Rock / Old"]
    page.move_menu.actions()[1].trigger()
    assert tree(page.model) == [
        ("Rock", [("Old", ["Deep", "Rock"])]), "Mix 10"]
    assert page._selected().data() == "Rock"
    answer("Inside")
    page.folder_action.trigger()
    assert page._selected().parent().data() == "Old"
    select(window, "Rock")
    answer(button=QMessageBox.StandardButton.No)
    page.delete_action.trigger()
    assert len(tree(page.model)) == 2
    answer()
    page.delete_action.trigger()
    select(window, "Mix 10")
    page.delete_action.trigger()
    assert window.message.text() == "You have not saved any queue yet."
    assert not page.delete_action.isEnabled()


def test_name_taken(window, answer):
    """The user is told why a queue keeps its name."""
    select(window, "mix 2")
    answer("Mix 10")
    window.saved_queues.rename_action.trigger()
    assert "Mix 10" in window.statusBar().currentMessage()


class FakeDrop:
    """What the tree needs from the event of a drop."""

    def __init__(self, source, point):
        self.source = lambda: source
        self.position = lambda: QPointF(point)
        self.accept = lambda: None


def test_drop(window, monkeypatch):
    """Dropping moves to the folder, which stays expanded, or out of it."""
    view = window.saved_queues.tree
    model = window.saved_queues.model
    window.show()
    positions = QAbstractItemView.DropIndicatorPosition

    def drop(target, position):
        class FakeDrag(QDrag):
            """Drop on the target, and tell that the row was moved."""

            def exec(self, _actions):
                view.dropEvent(
                    FakeDrop(view, view.visualRect(target).center()))
                return Qt.DropAction.MoveAction

        monkeypatch.setattr(view, "dropIndicatorPosition", lambda: position)
        monkeypatch.setattr(saved_queues_page, "QDrag", FakeDrag)
        view.startDrag(Qt.DropAction.MoveAction)
        # Nothing is lost, neither in the view nor in the file.
        assert len(model.queues(ROOT)) == 3
        assert tree(SavedQueuesModel()) == tree(model)

    select(window, "Mix 10")
    drop(model.children(ROOT)[0], positions.OnItem)
    assert tree(model)[0] == ("Rock", [("Old", ["Deep"]), "Mix 10"])
    select(window, "Rock", "Old")
    drop(model.children(ROOT)[1], positions.BelowItem)
    assert tree(model) == [("Old", ["Deep"]), ("Rock", ["Mix 10"]), "mix 2"]
    assert view.isExpanded(model.children(ROOT)[0])

"""Tests of the histories, the menus and the options."""

import pytest
from conftest import make_item
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from koei.history import History
from koei.main_window import HISTORY_SECTION, MainWindow
from koei.settings_dialog import SettingsDialog
from koei.utils import read_cache_size


@pytest.fixture
def window(qtbot, backend):
    """Return a window whose user has signed in."""
    window = MainWindow(backend)
    qtbot.addWidget(window)
    backend.ready.emit(True)
    backend.set_state()
    return window


def play(backend, number, playback=2):
    """Report a song as MusicKit does, with its own type."""
    backend.set_state(
        playback=playback, item=make_item(number, type="song"))


def test_order_and_limit(qapp, settings):
    """The latest item is first, once, and the oldest ones are dropped."""
    history = History(settings, "test", str.casefold)
    assert history.limit == 25
    for number in range(30):
        history.add(f"Term {number}")
    history.add("TERM 10")
    assert len(history.items) == 25
    assert history.items[:2] == ["TERM 10", "Term 29"]
    assert "Term 10" not in history.items
    history.set_limit(3)
    loaded = History(settings, "test", str.casefold)
    assert loaded.limit == 3
    assert loaded.items == ["TERM 10", "Term 29", "Term 28"]
    loaded.set_limit(0)
    loaded.add("Other")
    assert loaded.items == []


@pytest.mark.parametrize("text", ["{", "3", "[3]", "null"])
def test_damaged_settings(qapp, settings, text):
    """A history that cannot be read is empty."""
    settings.setValue("history/test", text)
    assert History(settings, "test", str.casefold).items == []


def test_played_songs(window, backend):
    """Songs are recorded when they sound, and played from the history."""
    play(backend, 1, playback=1)
    assert window.played.items == []
    play(backend, 1)
    play(backend, 1)
    play(backend, 2)
    assert [item["id"] for item in window.played.items] == ["i.2", "i.1"]
    window.go_to_section(HISTORY_SECTION)
    assert window.sidebar.currentItem().text() == "History"
    assert not window.clear_played_button.isHidden()
    window._activate(window.model.index(1))
    assert backend.commands[-1] == ("enqueue", ["i.1"], ["1"], "end")
    play(backend, 3)
    assert window.model.items[0]["id"] == "i.3"


def test_clear_played_songs(window, backend, confirm):
    """The history is emptied, and the current song does not come back."""
    play(backend, 1)
    window.go_to_section(HISTORY_SECTION)
    confirm["answer"] = QMessageBox.StandardButton.No
    window.clear_played_button.click()
    window.menus.clear_played.trigger()
    assert confirm["asked"] == 2 and window.model.rowCount() == 1
    confirm["answer"] = QMessageBox.StandardButton.Yes
    window.clear_played_button.click()
    play(backend, 1)
    assert window.played.items == []
    assert window.model.rowCount() == 0
    assert not window.clear_played_button.isEnabled()
    assert not window.menus.clear_played.isEnabled()
    window.go_to_section("songs")
    assert window.clear_played_button.isHidden()


def test_history_after_restart(qtbot, window, backend):
    """Both histories are kept between runs."""
    play(backend, 1)
    window.search.setText("Term")
    window._search()
    other = MainWindow(backend)
    qtbot.addWidget(other)
    assert other.played.items[0]["title"] == "Song 1"
    assert other.search_box.itemText(0) == "Term"
    assert other.search.text() == ""


def test_search_history(qtbot, window, backend, confirm):
    """Each search is done once, and can be repeated from the list."""
    for term in ("One", "Two", "One"):
        count = len(backend.requests)
        window.search.setText(term)
        qtbot.keyClick(window.search, Qt.Key.Key_Return)
        assert len(backend.requests) == count + 1
        assert window.search.text() == term
    box = window.search_box
    assert [box.itemText(i) for i in range(box.count())] == ["One", "Two"]
    box.setCurrentIndex(1)
    box.activated.emit(1)
    assert backend.requests[-1][1]["term"] == "Two"
    assert box.itemText(0) == "Two"
    confirm["answer"] = QMessageBox.StandardButton.No
    window.clear_searches_button.click()
    assert box.count() == 2
    confirm["answer"] = QMessageBox.StandardButton.Yes
    window.menus.clear_searches.trigger()
    assert box.count() == 0
    assert window.search.text() == "Two"
    assert not window.clear_searches_button.isEnabled()


def test_leaving_the_search(qtbot, window, backend):
    """It is not repeated, so the first click on a result is not lost."""
    window.show()
    window.activateWindow()
    window.search_box.setFocus()
    qtbot.waitUntil(window.search_box.hasFocus)
    qtbot.keyClicks(window.search_box, "One")
    qtbot.keyClick(window.search_box, Qt.Key.Key_Return)
    backend.reply([make_item(n, type="songs") for n in range(3)])
    count = len(backend.requests)
    row = window.model.index(1)
    qtbot.mouseClick(
        window.list.viewport(), Qt.MouseButton.LeftButton,
        pos=window.list.visualRect(row).center())
    assert window.list.hasFocus()
    assert window.list.selected_rows() == [1]
    assert len(backend.requests) == count


def test_menus(window, backend):
    """The menus follow the player and control it."""
    menus = window.menus
    backend.commands.clear()
    backend.set_state(
        playback=2, item=make_item(1), shuffle=True, repeat=2)
    assert menus.play.text() == "&Pause"
    assert menus.shuffle.isChecked()
    assert menus.repeat[2].isChecked()
    assert backend.commands == []
    menus.shuffle.trigger()
    menus.repeat[1].trigger()
    menus.play.trigger()
    assert backend.commands == [
        ("shuffle", False), ("repeat", 1), ("toggle",)]


def test_settings_dialog(qtbot, window):
    """The limits only change when the dialog is accepted."""
    for accept, expected in ((False, 25), (True, 5)):
        dialog = SettingsDialog(
            window.played, window.searches, window.lyrics, window.tray,
            window.session, window.settings, window)
        qtbot.addWidget(dialog)
        dialog.limits[window.searches].setValue(5)
        assert not dialog.close_to_tray.isChecked()
        dialog.close_to_tray.setChecked(True)
        assert dialog.resume.isEnabled() and dialog.resume.isChecked()
        dialog.keep_queue.setChecked(False)
        assert not dialog.resume.isEnabled()
        assert dialog.language.currentText() == "Language of Koei (English)"
        dialog.language.setCurrentIndex(dialog.language.findData("fr"))
        assert dialog.cache_size.text() == "500 MB"
        dialog.cache_size.setValue(800)
        if accept:
            dialog.accept()
        else:
            dialog.reject()
        assert window.searches.limit == expected
        assert window.tray.close_to_tray == accept
        assert window.lyrics.target_language == ("fr" if accept else "en")
        assert window.session.keep_queue != accept
        assert read_cache_size(window.settings) == (800 if accept else 500)
        assert window.session.resume
    assert window.played.limit == 25

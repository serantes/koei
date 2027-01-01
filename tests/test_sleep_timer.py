"""Tests of the sleep timer, and of the shortcuts of the playback."""

import pytest
from conftest import make_item
from PySide6.QtCore import Qt

from koei import player_bar, sleep_timer
from koei.main_window import MainWindow
from koei.sleep_timer import AFTER_SONG, MINUTES, OFF

Key = Qt.Key
Modifier = Qt.KeyboardModifier
SONG = make_item(1, type="song")


@pytest.fixture
def window(qtbot, backend):
    """Return a window that is seen and whose song is playing."""
    window = MainWindow(backend)
    qtbot.addWidget(window)
    backend.ready.emit(True)
    play(backend)
    window.show()
    window.list.setFocus()
    backend.commands.clear()
    return window


def play(backend, **changes):
    """Report the playback of a song of 200 seconds."""
    backend.set_state(**{
        "playback": 2, "position": 60, "duration": 200, "item": SONG,
        **changes})


def choose(window, choice):
    """Choose a time in the menu."""
    menu = window.menus.sleep_menu
    menu.choices[choice].trigger()
    assert [action for action in menu.actions() if action.isChecked()] == [
        menu.choices[choice]]


def time_left(window):
    """Return what the button of the status bar says, if it is seen."""
    button = window.menus.sleep_button
    return "" if button.isHidden() else button.text()


def test_minutes(monkeypatch, qtbot, window, backend):
    """The music is paused when they have passed."""
    assert window.menus.sleep_menu.choices[OFF].isChecked()
    assert not time_left(window)
    choose(window, 30)
    assert time_left(window) == "Stops in 30 minutes"
    monkeypatch.setattr(sleep_timer, "MINUTE_MS", 3)
    choose(window, 15)
    assert ("pause",) not in backend.commands
    qtbot.waitUntil(lambda: ("pause",) in backend.commands)
    assert window.sleep_timer.choice == OFF and not time_left(window)
    assert window.statusBar().currentMessage() == (
        "The sleep timer has paused the music.")


@pytest.mark.parametrize("minutes", MINUTES)
def test_first_minutes(window, minutes):
    """At the beginning, those that the user has chosen are left."""
    for _attempt in range(20):
        choose(window, minutes)
        assert time_left(window) == f"Stops in {minutes} minutes"


def test_minutes_left(monkeypatch, qtbot, window):
    """They are shown while they pass."""
    monkeypatch.setattr(sleep_timer, "MINUTE_MS", 20)
    window.sleep_timer.update_timer.setInterval(5)
    choose(window, 15)
    qtbot.waitUntil(lambda: time_left(window) == "Stops in 1 minute")


def test_without_music(monkeypatch, qtbot, window, backend):
    """If it has stopped by itself, it does not go on later."""
    monkeypatch.setattr(sleep_timer, "MINUTE_MS", 1)
    play(backend, playback=0)
    choose(window, 15)
    qtbot.waitUntil(lambda: window.sleep_timer.choice == OFF)
    assert ("pause",) in backend.commands
    assert not window.statusBar().currentMessage()


def test_cancel(window, backend):
    """Another choice replaces the previous one."""
    choose(window, 30)
    choose(window, AFTER_SONG)
    assert not window.sleep_timer.timer.isActive()
    assert backend.commands[-1] == ("stopAfterSong", True)
    choose(window, 45)
    assert backend.commands[-1] == ("stopAfterSong", False)
    choose(window, OFF)
    assert not window.sleep_timer.timer.isActive() and not time_left(window)


def test_after_the_song(window, backend):
    """The player does it, and tells when."""
    choose(window, AFTER_SONG)
    assert time_left(window) == "Stops after this song"
    # This one was sent before the player knew it.
    play(backend)
    assert window.sleep_timer.choice == AFTER_SONG
    play(backend, stopsAfterSong=True)
    play(backend, stopsAfterSong=True, item=make_item(2, type="song"))
    assert window.sleep_timer.choice == AFTER_SONG
    play(backend, playback=3)
    assert window.sleep_timer.choice == OFF and not time_left(window)
    assert "sleep timer" in window.statusBar().currentMessage()


def test_page_that_is_loaded_again(window, backend):
    """The new player is told too."""
    choose(window, AFTER_SONG)
    play(backend, stopsAfterSong=True)
    backend.commands.clear()
    backend.ready.emit(True)
    assert ("stopAfterSong", True) in backend.commands
    play(backend)
    assert window.sleep_timer.choice == AFTER_SONG


def test_volume_keys(qtbot, window, backend):
    """They change the volume, in steps, until its limits."""
    window.panel.tabs.setCurrentIndex(0)
    for key, expected in ((Key.Key_Up, 0.85), (Key.Key_Down, 0.8),
                          (Key.Key_Down, 0.75)):
        qtbot.keyClick(window.list, key, Modifier.ControlModifier)
        assert backend.commands[-1] == ("volume", expected)
    for _press in range(20):
        qtbot.keyClick(window.list, Key.Key_Up, Modifier.ControlModifier)
    assert backend.commands[-1] == ("volume", 1)


@pytest.mark.parametrize("panel", [True, False])
def test_mute(qtbot, window, backend, panel, settings):
    """The volume comes back, and it is the one that is kept."""
    window.show_panel(panel)
    controls = window.controls()
    assert (controls is window.player) != panel
    assert controls.mute_button.toolTip() == "Mute"
    qtbot.keyClick(window.list, Key.Key_M, Modifier.ControlModifier)
    assert backend.commands[-1] == ("volume", 0)
    play(backend, volume=0)
    assert window.menus.mute.isChecked()
    for bar in (window.player, window.panel.controls):
        assert bar.volume.value() == 0
        assert bar.mute_button.toolTip() == "Unmute"
    window._save()
    assert settings.value("volume", type=int) == 80
    controls.mute_button.click()
    assert backend.commands[-1] == ("volume", 0.8)
    play(backend, volume=0.8)
    assert not window.menus.mute.isChecked()


def test_start_without_sound(qtbot, backend, settings):
    """There is a volume to which to go back."""
    settings.setValue("volume", 0)
    window = MainWindow(backend)
    qtbot.addWidget(window)
    window.controls().toggle_mute()
    assert backend.commands[-1] == ("volume", 0.8)


@pytest.mark.parametrize("panel", [True, False])
def test_seek_keys(monkeypatch, qtbot, window, backend, panel):
    """They move the song once, when they stop."""
    monkeypatch.setattr(player_bar, "GATHER_MS", 20)
    window.show_panel(panel)
    window.controls().position.gather_timer.setInterval(20)
    keys = Modifier.ControlModifier | Modifier.ShiftModifier
    for key in (Key.Key_Right, Key.Key_Right, Key.Key_Left, Key.Key_Right):
        qtbot.keyClick(window.list, key, keys)
    assert not backend.commands
    qtbot.waitUntil(lambda: bool(backend.commands))
    assert backend.commands == [("seek", 70)]


def test_keys_in_the_fields(qtbot, window, backend):
    """Where there is a text, they select words as always."""
    window.search.setText("one two")
    window.focus_search()
    window.search.end(False)
    keys = Modifier.ControlModifier | Modifier.ShiftModifier
    qtbot.keyClick(window.search_box, Key.Key_Left, keys)
    assert window.search.selectedText() == "two"
    qtbot.wait(50)
    assert not backend.commands

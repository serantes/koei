"""Tests of the progress bar of the song."""

import pytest
from conftest import make_item
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication

from koei import player_bar
from koei.account import Account
from koei.artwork import ArtworkLoader
from koei.player_bar import PlayerBar
from koei.song_panel import SongControls

Key = Qt.Key


@pytest.fixture(params=[PlayerBar, SongControls])
def controls(request, qtbot, backend, monkeypatch):
    """Return the controls of a song that is at its first minute."""
    monkeypatch.setattr(player_bar, "GATHER_MS", 50)
    monkeypatch.setattr(player_bar, "JUMP_MS", 200)
    controls = request.param(
        backend, ArtworkLoader(backend), Account(backend, backend), 80)
    qtbot.addWidget(controls)
    controls.resize(800, controls.sizeHint().height())
    controls.show()
    play(backend, 60)
    backend.commands.clear()
    return controls


def play(backend, position, number=1):
    """Report the position of a song of 200 seconds."""
    backend.set_state(playback=2, position=position, duration=200,
                      item=make_item(number, type="song"))


def shown(controls):
    """Return the second of the handle and the texts beside it."""
    return (controls.position.value(), controls.elapsed.text(),
            controls.total.text())


def times(controls, second, elapsed, left):
    """Return what has to be shown; the panel has the time that is left."""
    return (second, elapsed,
            left if isinstance(controls, SongControls) else "3:20")


def test_keys(qtbot, backend, controls):
    """The song jumps only once, when the keys stop."""
    for key in (Key.Key_Right, Key.Key_Right, Key.Key_PageUp, Key.Key_Left):
        qtbot.keyClick(controls.position, key)
    chosen = times(controls, 95, "1:35", "-1:45")
    assert shown(controls) == chosen and not backend.commands
    # The song goes on meanwhile, and the handle does not go back.
    play(backend, 61)
    assert shown(controls) == chosen
    qtbot.waitUntil(lambda: bool(backend.commands))
    play(backend, 62)
    assert shown(controls) == chosen
    play(backend, 96)
    assert shown(controls) == times(controls, 96, "1:36", "-1:44")
    play(backend, 5)
    assert shown(controls) == times(controls, 5, "0:05", "-3:15")
    assert backend.commands == [("seek", 95)]


def test_jump_that_fails(qtbot, backend, controls):
    """The handle returns to where the song really is."""
    qtbot.keyClick(controls.position, Key.Key_End)
    qtbot.waitUntil(lambda: backend.commands == [("seek", 200)])
    play(backend, 62)
    assert controls.position.value() == 200
    qtbot.waitUntil(lambda: not controls.position.jump_timer.isActive())
    play(backend, 63)
    assert shown(controls) == times(controls, 63, "1:03", "-2:17")


@pytest.mark.parametrize(("steps", "second"), [(1, 75), (-2, 30)])
def test_wheel(qtbot, backend, controls, steps, second):
    """The wheel moves the song too."""
    QApplication.setWheelScrollLines(3)
    slider = controls.position
    for _ in range(abs(steps)):
        QApplication.sendEvent(slider, QWheelEvent(
            QPointF(5, 5), slider.mapToGlobal(QPointF(5, 5)), QPoint(),
            QPoint(0, 120 if steps > 0 else -120), Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase,
            False))
    assert slider.value() == second
    qtbot.waitUntil(lambda: backend.commands == [("seek", second)])


def test_drag(qtbot, backend, controls):
    """The time under the pointer is seen before releasing the button."""
    slider = controls.position
    left = Qt.MouseButton.LeftButton
    middle = slider.rect().center()
    qtbot.mousePress(slider, left, pos=middle)
    second = slider.value()
    assert second == pytest.approx(100, abs=5)
    assert controls.elapsed.text() == f"1:{second - 60:02}"
    qtbot.mouseMove(slider, QPoint(slider.width() - 1, middle.y()))
    play(backend, 61)
    assert shown(controls) == times(controls, 200, "3:20", "-0:00")
    qtbot.wait(100)
    assert not backend.commands
    qtbot.mouseRelease(slider, left, pos=QPoint(
        slider.width() - 1, middle.y()))
    assert backend.commands == [("seek", 200)]


def test_another_song(qtbot, backend, controls):
    """What was chosen for a song does not change the next one."""
    qtbot.keyClick(controls.position, Key.Key_Right)
    play(backend, 0, number=2)
    assert controls.position.value() == 0
    qtbot.keyClick(controls.position, Key.Key_Left)
    qtbot.wait(100)
    assert not backend.commands
    # Neither does a jump to its end.
    qtbot.keyClick(controls.position, Key.Key_End)
    qtbot.waitUntil(lambda: backend.commands == [("seek", 200)])
    play(backend, 1, number=3)
    assert controls.position.value() == 1

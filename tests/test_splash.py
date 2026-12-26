"""Tests of the splash screen."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from koei import splash as splash_module
from koei.app import IMAGES_DIR
from koei.splash import SplashScreen


@pytest.fixture
def window(qtbot):
    """Return a hidden window."""
    window = QWidget()
    qtbot.addWidget(window)
    return window


@pytest.fixture
def splash(qtbot, backend, window):
    """Return a visible splash screen that waits for the backend."""
    splash = SplashScreen(IMAGES_DIR / "splash.jpeg")
    qtbot.addWidget(splash)
    assert not splash.pixmap().isNull()
    splash.show_now()
    assert splash.painted
    splash.wait_for(backend.ready, window)
    assert not window.isVisible()
    return splash


def test_ready(splash, backend, window):
    """The window opens once, although the page is loaded again."""
    backend.ready.emit(True)
    assert window.isVisible() and not splash.isVisible()
    window.hide()
    backend.ready.emit(True)
    assert not window.isVisible()


def test_click(qtbot, splash, window):
    """A click opens the window at once."""
    qtbot.mouseClick(splash, Qt.MouseButton.LeftButton)
    assert window.isVisible() and not splash.isVisible()


def test_time_limit(qtbot, monkeypatch, backend, window):
    """The window opens although the page never loads."""
    monkeypatch.setattr(splash_module, "MAX_WAIT_MS", 50)
    splash = SplashScreen(IMAGES_DIR / "splash.jpeg")
    qtbot.addWidget(splash)
    splash.show()
    splash.wait_for(backend.ready, window)
    qtbot.waitUntil(window.isVisible)
    assert not splash.isVisible()

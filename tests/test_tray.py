"""Tests of the icon in the system tray."""

import pytest
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QApplication, QDialog, QSystemTrayIcon

from koei.main_window import MainWindow
from koei.tray import TrayIcon


class UserClose(QCloseEvent):
    """Close event of the button of the window."""

    def spontaneous(self):
        """Return that it does not come from the program."""
        return True


@pytest.fixture
def quits(monkeypatch):
    """Return a list with an element for each time the program quits."""
    calls = []
    monkeypatch.setattr(QApplication, "quit", lambda: calls.append(True))
    return calls


@pytest.fixture
def has_tray(monkeypatch):
    """Pretend that the desktop has a system tray."""
    monkeypatch.setattr(TrayIcon, "can_hide", lambda _self: True)


@pytest.fixture
def window(qtbot, backend, quits):
    """Return a visible window."""
    window = MainWindow(backend)
    qtbot.addWidget(window)
    window.show()
    return window


def close(window):
    """Press the close button; return whether the window accepts it."""
    event = UserClose()
    window.closeEvent(event)
    return event.isAccepted()


def test_close_quits_by_default(has_tray, window, quits):
    """The tray is only used if the user chooses it."""
    assert close(window)
    assert quits


def test_close_to_tray(has_tray, window, quits):
    """The window is hidden, and quitting still works."""
    window.tray.set_close_to_tray(True)
    assert not close(window)
    assert not window.isVisible()
    assert not quits
    window.tray.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
    assert window.isVisible()
    window.menus.quit.trigger()
    assert not window.isVisible()
    assert quits


def test_quit_while_hidden(has_tray, window, quits):
    """The program also ends if the window is in the tray."""
    window.hide_in_tray()
    window.menus.quit.trigger()
    assert quits


def test_setting_is_kept(window, backend, qtbot):
    """The option is read when the program starts."""
    window.tray.set_close_to_tray(True)
    other = MainWindow(backend)
    qtbot.addWidget(other)
    assert other.tray.close_to_tray


def test_without_tray(window, quits):
    """The window is never hidden if it could not be opened again."""
    window.tray.set_close_to_tray(True)
    window.hide_in_tray()
    assert window.isVisible()
    assert close(window)
    assert quits


def test_minimize(qtbot, has_tray, window, quits):
    """A minimized window goes to the tray and comes back as it was."""
    window.showMinimized()
    qtbot.waitUntil(lambda: not window.isVisible())
    assert not quits
    window.tray.toggle_window()
    assert window.isVisible()
    assert not window.isMinimized()


def test_open_dialog(qtbot, has_tray, window):
    """The window stays while it has an open dialog."""
    dialog = QDialog(window)
    dialog.open()
    window.hide_in_tray()
    assert window.isVisible()
    dialog.close()


def test_menu(has_tray, window, backend):
    """The menu has the controls, and says what it does to the window."""
    texts = [action.text() for action in window.tray.menu.actions()
             if not action.isSeparator()]
    assert texts == ["Hide the window", "&Play", "&Stop", "P&revious",
                     "&Next", "&Quit"]
    window.tray.toggle_action.trigger()
    assert not window.isVisible()
    assert window.tray.toggle_action.text() == "Show the window"
    window.menus.next.trigger()
    assert backend.commands[-1] == ("next",)

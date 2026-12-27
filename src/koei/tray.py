"""Icon in the system tray, where the window can be hidden."""

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .constants import APP_NAME
from .i18n import i18nc

CLOSE_SETTING = "closeToTray"


class TrayIcon(QSystemTrayIcon):
    """Shows or hides the window and has the basic controls."""

    def __init__(self, window):
        super().__init__(
            QIcon.fromTheme(APP_NAME, QApplication.windowIcon()), window)
        self.window = window
        self.close_to_tray = window.settings.value(CLOSE_SETTING, False, bool)
        self.menu = QMenu(window)
        self.toggle_action = self.menu.addAction("", self.toggle_window)
        self.menu.addSeparator()
        menus = window.menus
        for action in (menus.play, menus.stop, menus.previous, menus.next):
            self.menu.addAction(action)
        self.menu.addSeparator()
        self.menu.addAction(menus.quit)
        self.setContextMenu(self.menu)
        self.setToolTip(window.windowTitle())
        window.windowTitleChanged.connect(self.setToolTip)
        self.activated.connect(self._on_activated)
        self.update_window()
        self.show()

    def set_close_to_tray(self, enabled):
        """Choose whether closing the window only hides it."""
        self.close_to_tray = enabled
        self.window.settings.setValue(CLOSE_SETTING, enabled)

    def can_hide(self):
        """Return whether there is a tray from which to open the window."""
        return self.isSystemTrayAvailable()

    def toggle_window(self):
        """Hide the window, or show it if it is not visible."""
        if self.window.isVisible() and not self.window.isMinimized():
            self.window.hide_in_tray()
        else:
            self.window.show_window()

    def update_window(self):
        """Describe what the first action does to the window now."""
        self.toggle_action.setText(
            i18nc("@action:inmenu", "Hide the window")
            if self.window.isVisible()
            else i18nc("@action:inmenu", "Show the window")
        )

    def _on_activated(self, reason):
        if reason != QSystemTrayIcon.ActivationReason.Trigger:
            return
        # It may be in another virtual desktop.
        if self.window.isVisible() and not self.window.windowHandle(
                ).isExposed():
            self.window.show_window()
        else:
            self.toggle_window()

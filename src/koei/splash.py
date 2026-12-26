"""Splash screen shown while the web player loads."""

from PySide6.QtCore import QDeadlineTimer, QEventLoop, Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QSplashScreen

SPLASH_SIZE = 480
MAX_WAIT_MS = 6000
MAX_PAINT_MS = 1000


class SplashScreen(QSplashScreen):
    """Hides the main window until the player is ready, or for a while."""

    def __init__(self, path):
        super().__init__()
        ratio = self.devicePixelRatio()
        size = round(SPLASH_SIZE * ratio)
        pixmap = QPixmap(str(path)).scaled(
            size, size, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation)
        pixmap.setDevicePixelRatio(ratio)
        self.setPixmap(pixmap)
        self.window_to_open = None
        self.painted = False

    def show_now(self):
        """Show the image before the program goes on.

        Loading the web engine blocks the event loop, and Wayland needs
        several events before it lets a window draw.
        """
        self.show()
        deadline = QDeadlineTimer(MAX_PAINT_MS)
        while not self.painted and not deadline.hasExpired():
            QApplication.processEvents(
                QEventLoop.ProcessEventsFlag.AllEvents, 50)
        QApplication.processEvents()

    def paintEvent(self, event):
        """Draw the image and remember that it is visible."""
        super().paintEvent(event)
        self.painted = True

    def wait_for(self, ready, window):
        """Open the window on the ready signal, a click or the time limit."""
        self.window_to_open = window
        ready.connect(self.open_window)
        QTimer.singleShot(MAX_WAIT_MS, self, self.open_window)

    def open_window(self, *_args):
        """Replace the splash screen with the window, only once."""
        window, self.window_to_open = self.window_to_open, None
        if window:
            window.show()
            self.finish(window)

    def mousePressEvent(self, _event):
        """Open the window without waiting any longer."""
        self.open_window()

"""Timer that stops the music when the user goes to sleep."""

from math import ceil

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QIcon
from PySide6.QtWidgets import QMenu, QToolButton

from .i18n import i18nc, i18ncp

# What can be chosen, apart from some minutes.
OFF, AFTER_SONG = 0, -1
MINUTES = (15, 30, 45, 60, 90, 120)
MINUTE_MS = 60000
# How often the time that is left is shown again.
UPDATE_MS = 10000
# Height of the button that is not taken by its text.
BUTTON_MARGIN = 4


class SleepTimer(QObject):
    """Pauses the music after some minutes, or when the song ends.

    The bridge takes care of the end of the song, because the next one starts
    without any silence.

    Attributes:
        choice: Minutes that the user has chosen, AFTER_SONG or OFF.

    Signals:
        changed: The choice is another one, or there is less time left.
        finished: The music has been paused.
    """

    changed = Signal()
    finished = Signal()

    def __init__(self, backend, parent=None):
        super().__init__(parent)
        self.backend = backend
        self.choice = OFF
        # Whether the player knows that it has to stop after the song.
        self.is_expected = False
        # The others may end a bit later, and a minute too many would be seen.
        self.timer = QTimer(
            self, singleShot=True, timerType=Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self._on_timeout)
        self.update_timer = QTimer(self, interval=UPDATE_MS)
        self.update_timer.timeout.connect(self.changed)
        backend.state_changed.connect(self._on_state)
        backend.ready.connect(lambda _authorized: self._on_ready())

    def start(self, choice):
        """Start to count, instead of what was chosen before.

        Args:
            choice: Minutes, AFTER_SONG or OFF.
        """
        self.choice = choice
        self.is_expected = False
        if choice > 0:
            self.timer.start(choice * MINUTE_MS)
            self.update_timer.start()
        else:
            self.timer.stop()
            self.update_timer.stop()
        self.backend.command("stopAfterSong", choice == AFTER_SONG)
        self.changed.emit()

    def minutes_left(self):
        """Return the minutes that are left, without decimals."""
        return max(ceil(self.timer.remainingTime() / MINUTE_MS), 1)

    def _on_timeout(self):
        was_playing = self.backend.is_playing()
        # Also if it has stopped by itself, because it would be resumed.
        self.backend.command("pause")
        self.start(OFF)
        if was_playing:
            self.finished.emit()

    def _on_state(self, state):
        if self.choice != AFTER_SONG:
            return
        if state["stopsAfterSong"]:
            self.is_expected = True
        elif self.is_expected:
            self.start(OFF)
            self.finished.emit()

    def _on_ready(self):
        # The page is another one, and it does not know it.
        if self.choice == AFTER_SONG:
            self.start(AFTER_SONG)


class SleepMenu(QMenu):
    """Times that can be chosen."""

    def __init__(self, timer, parent=None):
        super().__init__(i18nc("@title:menu", "S&leep timer"), parent)
        self.timer = timer
        self.setIcon(QIcon.fromTheme("player-time"))
        group = QActionGroup(self)
        self.choices = {}
        for choice, text in (
                (OFF, i18nc("@action:inmenu sleep timer", "&Off")),
                *((minutes, i18ncp(
                    "@action:inmenu", "%1 minute", "%1 minutes", minutes))
                  for minutes in MINUTES),
                (AFTER_SONG,
                 i18nc("@action:inmenu", "At the &end of the song"))):
            action = QAction(text, group, checkable=True)
            action.triggered.connect(
                lambda _checked=False, choice=choice: timer.start(choice))
            self.choices[choice] = action
        self.addActions(group.actions())
        timer.changed.connect(self._show_choice)
        self._show_choice()

    def _show_choice(self):
        self.choices[self.timer.choice].setChecked(True)


class SleepButton(QToolButton):
    """Time that is left, only seen while there is any, with the menu."""

    def __init__(self, timer, menu, parent=None):
        super().__init__(parent)
        self.timer = timer
        self.setIcon(menu.icon())
        self.setToolButtonStyle(
            self.toolButtonStyle().ToolButtonTextBesideIcon)
        self.setAutoRaise(True)
        # The bar would be higher, also while the button is not seen.
        self.setMaximumHeight(self.fontMetrics().height() + BUTTON_MARGIN)
        self.setToolTip(i18nc("@info:tooltip", "Sleep timer"))
        self.setMenu(menu)
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        timer.changed.connect(self._show_time)
        self._show_time()

    def _show_time(self):
        choice = self.timer.choice
        self.setVisible(choice != OFF)
        if choice == AFTER_SONG:
            self.setText(i18nc("@info:status", "Stops after this song"))
        elif choice != OFF:
            self.setText(i18ncp(
                "@info:status", "Stops in %1 minute", "Stops in %1 minutes",
                self.timer.minutes_left()))

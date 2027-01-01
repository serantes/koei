"""Current song and playback controls."""

from math import ceil

from PySide6.QtCore import QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QPainter, QPainterPath, QPalette
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .constants import (
    DEFAULT_VOLUME,
    REPEAT_ALL,
    REPEAT_NONE,
    REPEAT_ONE,
)
from .i18n import i18nc
from .utils import format_time, join_details
from .widgets import ElidedLabel, SeekSlider, star_icon

COVER_SIZE = 72
COVER_RADIUS = 6
# Seconds that the arrows and the page keys move the song.
STEP_SECONDS, PAGE_SECONDS = 5, 30
# What the shortcuts change the volume, and the icons of its levels.
VOLUME_STEP = 5
VOLUME_ICONS = ("audio-volume-low", "audio-volume-medium", "audio-volume-high")
# Time without keys or wheel after which the song jumps. The player gets stuck
# if it has to do it for each of them.
GATHER_MS = 300
# Time that the player may take to jump. Meanwhile it can still tell where it
# was, so what it says is ignored unless it is this near.
JUMP_MS = 3000
JUMP_MARGIN = 2


class Cover(QWidget):
    """Artwork, as big as its space and with rounded corners."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pixmap = None

    def set_pixmap(self, pixmap):
        """Change the artwork, or remove it if there is none."""
        self.pixmap = pixmap
        self.update()

    def paintEvent(self, _event):
        """Draw the artwork, or its place."""
        side = min(self.width(), self.height())
        painter = QPainter(self)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.SmoothPixmapTransform)
        painter.translate((self.width() - side) // 2, 0)
        path = QPainterPath()
        path.addRoundedRect(0, 0, side, side, COVER_RADIUS, COVER_RADIUS)
        painter.setClipPath(path)
        if self.pixmap:
            painter.drawPixmap(0, 0, side, side, self.pixmap)
        else:
            painter.fillPath(
                path, self.palette().color(QPalette.ColorRole.Midlight))


class ProgressSlider(SeekSlider):
    """Position of the song, which the user can change.

    It follows the song, except while the user chooses another position and
    until the player gets there.

    Signals:
        moved: Second to which the user has moved the handle.
        chosen: Second in which the song has to go on.
    """

    moved = Signal(int)
    chosen = Signal(int)

    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setSingleStep(STEP_SECONDS)
        self.setPageStep(PAGE_SECONDS)
        self.gather_timer = QTimer(self, singleShot=True, interval=GATHER_MS)
        self.gather_timer.timeout.connect(self._choose)
        self.jump_timer = QTimer(self, singleShot=True, interval=JUMP_MS)
        self.sliderPressed.connect(lambda: self.moved.emit(self.value()))
        self.actionTriggered.connect(self._on_action)
        self.sliderReleased.connect(self._choose)

    def follow(self, position, duration):
        """Show the position of the song, and return whether it is shown."""
        if (self.isSliderDown() or self.gather_timer.isActive()
                or (self.jump_timer.isActive()
                    and abs(position - self.value()) > JUMP_MARGIN)):
            return False
        self.jump_timer.stop()
        self.setRange(0, int(duration))
        self.setValue(int(position))
        return True

    def forget(self):
        """Forget what was chosen, because the song is another one."""
        self.gather_timer.stop()
        self.jump_timer.stop()

    def _on_action(self, _action):
        """Tell that the mouse, a key or the wheel has moved the handle."""
        # The value is still the previous one.
        if self.sliderPosition() == self.value():
            return
        self.moved.emit(self.sliderPosition())
        if not self.isSliderDown():
            self.gather_timer.start()

    def _choose(self):
        self.gather_timer.stop()
        self.jump_timer.start()
        self.chosen.emit(self.value())


class PlayerControls(QWidget):
    """Widgets with the current song and the controls, still without layout.

    Signals:
        panel_toggled: The user wants to show or hide the panel of the song.
        menu_requested: The user wants to see what can be done with the song,
            in that point of the screen.
    """

    panel_toggled = Signal(bool)
    menu_requested = Signal(QPoint)
    cover_pixels = COVER_SIZE * 2

    def __init__(self, backend, artwork, account, volume, parent=None):
        super().__init__(parent)
        self.backend = backend
        self.artwork = artwork
        self.account = account
        self.item = None
        self.is_signed_in = False
        self.repeat = REPEAT_NONE

        self.cover = Cover()
        self.title = ElidedLabel()
        font = self.title.font()
        font.setBold(True)
        self.title.setFont(font)
        self.subtitle = ElidedLabel()
        for widget in (self.cover, self.title, self.subtitle):
            widget.setContextMenuPolicy(
                Qt.ContextMenuPolicy.CustomContextMenu)
            widget.customContextMenuRequested.connect(
                lambda point, widget=widget:
                self.item and self.menu_requested.emit(
                    widget.mapToGlobal(point)))

        self.favorite_button = self._button("non-starred", None, "", "☆")
        self.favorite_button.setCheckable(True)
        self.favorite_button.clicked.connect(
            lambda checked: account.set_favorite([self.item], checked))
        self.favorite_button.hide()
        account.changed.connect(self._show_favorite)

        icons = QStyle.StandardPixmap
        self.shuffle_button = self._button(
            "media-playlist-shuffle",
            None,
            i18nc("@info:tooltip", "Shuffle"),
            "⤮",
        )
        self.shuffle_button.setCheckable(True)
        self.shuffle_button.clicked.connect(
            lambda checked: backend.command("shuffle", checked))
        self.previous_button = self._button(
            "media-skip-backward", icons.SP_MediaSkipBackward,
            i18nc("@info:tooltip", "Previous"))
        self.previous_button.clicked.connect(
            lambda: backend.command("previous"))
        self.play_button = self._button(
            "media-playback-start",
            icons.SP_MediaPlay,
            i18nc("@info:tooltip", "Play"),
        )
        self.play_button.clicked.connect(backend.toggle)
        self.next_button = self._button(
            "media-skip-forward",
            icons.SP_MediaSkipForward,
            i18nc("@info:tooltip", "Next"),
        )
        self.next_button.clicked.connect(lambda: backend.command("next"))
        self.repeat_button = self._button(
            "media-playlist-repeat",
            None,
            i18nc("@info:tooltip", "Repeat"),
            "⟳",
        )
        self.repeat_button.setCheckable(True)
        self.repeat_button.clicked.connect(self._cycle_repeat)

        self.position = ProgressSlider()
        self.position.moved.connect(self._show_times)
        self.position.chosen.connect(
            lambda second: backend.command("seek", second))
        self.elapsed = QLabel(format_time(0))
        self.total = QLabel(format_time(0))

        self.volume = SeekSlider(Qt.Orientation.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(volume)
        self.volume.setToolTip(i18nc("@info:tooltip", "Volume"))
        self.volume.valueChanged.connect(self._on_volume)
        # The last one with sound.
        self.audible_volume = volume or DEFAULT_VOLUME
        self.mute_button = self._button(
            "audio-volume-high", icons.SP_MediaVolume, "")
        self.mute_button.clicked.connect(self.toggle_mute)
        self._show_volume()

        self.panel_button = self._button(
            "view-media-lyrics",
            None,
            i18nc("@info:tooltip", "Show the song panel"),
            "♪",
        )
        self.panel_button.setCheckable(True)
        self.panel_button.clicked.connect(self.panel_toggled)

        backend.state_changed.connect(self._on_state)
        artwork.loaded.connect(lambda _url: self._show_cover())

    def _button(self, theme_name, fallback, tooltip, text=""):
        button = QToolButton()
        icon = QIcon.fromTheme(theme_name)
        if icon.isNull() and fallback is not None:
            icon = self.style().standardIcon(fallback)
        if icon.isNull():
            button.setText(text)
        button.setIcon(icon)
        button.setIconSize(QSize(22, 22))
        button.setAutoRaise(True)
        button.setToolTip(tooltip)
        return button

    def step_volume(self, steps):
        """Turn the volume up some steps, or down if they are negative."""
        self.volume.setValue(self.volume.value() + steps * VOLUME_STEP)

    def toggle_mute(self):
        """Remove the sound, or go back to the volume that there was."""
        self.volume.setValue(
            0 if self.volume.value() else self.audible_volume)

    def step_position(self, forward):
        """Move some seconds forward or back in the song."""
        action = self.position.SliderAction
        self.position.triggerAction(
            action.SliderSingleStepAdd if forward
            else action.SliderSingleStepSub)

    def _cycle_repeat(self):
        order = {REPEAT_NONE: REPEAT_ALL, REPEAT_ALL: REPEAT_ONE,
                 REPEAT_ONE: REPEAT_NONE}
        self.backend.command("repeat", order[self.repeat])

    def _on_volume(self, value):
        self.backend.command("volume", value / 100)
        self._show_volume()

    def _show_volume(self):
        """Show whether there is sound, and how much."""
        value = self.volume.value()
        if value:
            self.audible_volume = value
        level = ceil(value * len(VOLUME_ICONS) / 100)
        icons = QStyle.StandardPixmap
        self.mute_button.setIcon(QIcon.fromTheme(
            VOLUME_ICONS[level - 1] if value else "audio-volume-muted",
            self.style().standardIcon(
                icons.SP_MediaVolume if value
                else icons.SP_MediaVolumeMuted)))
        self.mute_button.setToolTip(
            i18nc("@info:tooltip", "Mute") if value
            else i18nc("@info:tooltip", "Unmute"))

    def _on_state(self, state):
        item = state["item"]
        is_same = item == self.item
        if not is_same or state["authorized"] != self.is_signed_in:
            self.is_signed_in = state["authorized"]
            if item:
                self.account.find(item)
        if not is_same:
            if not (item and self.item and item["id"] == self.item["id"]):
                self.position.forget()
            self.item = item
            self.title.set_full_text(item["title"] if item else "")
            self.subtitle.set_full_text(join_details(item) if item else "")
            self._show_cover()
            self._show_favorite()

        playing = self.backend.is_playing()
        icons = QStyle.StandardPixmap
        self.play_button.setIcon(QIcon.fromTheme(
            "media-playback-pause" if playing else "media-playback-start",
            self.style().standardIcon(
                icons.SP_MediaPause if playing else icons.SP_MediaPlay)))
        self.play_button.setToolTip(
            i18nc("@info:tooltip", "Pause")
            if playing
            else i18nc("@info:tooltip", "Play")
        )

        self.shuffle_button.setChecked(state["shuffle"])
        self.repeat = state["repeat"]
        self.repeat_button.setChecked(self.repeat != REPEAT_NONE)
        self.repeat_button.setToolTip({
            REPEAT_NONE: i18nc("@info:tooltip", "Repeat: off"),
            REPEAT_ONE: i18nc("@info:tooltip", "Repeat: one song"),
            REPEAT_ALL: i18nc("@info:tooltip", "Repeat: all"),
        }.get(self.repeat, i18nc("@info:tooltip", "Repeat")))
        self.repeat_button.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
            if self.repeat == REPEAT_ONE
            else Qt.ToolButtonStyle.ToolButtonIconOnly)
        if not self.repeat_button.icon().isNull():
            self.repeat_button.setText(
                "1" if self.repeat == REPEAT_ONE else "")

        if self.position.follow(state["position"], state["duration"]):
            self._show_times(state["position"])
        volume = round((state["volume"] or 0) * 100)
        if volume != self.volume.value() and not self.volume.isSliderDown():
            self.volume.blockSignals(True)
            self.volume.setValue(volume)
            self.volume.blockSignals(False)
            self._show_volume()

    def _show_favorite(self):
        """Show whether the song is a favorite, once it is known."""
        favorite = (self.account.status(self.item).favorite if self.item
                    else None)
        button = self.favorite_button
        button.setVisible(favorite is not None)
        button.setChecked(bool(favorite))
        button.setToolTip(
            i18nc("@info:tooltip", "Remove from favorites") if favorite
            else i18nc("@info:tooltip", "Add to favorites"))
        icon = star_icon(favorite)
        button.setIcon(icon)
        button.setText("" if not icon.isNull() else "★" if favorite else "☆")

    def _show_times(self, second):
        """Show a position of the song, and its length."""
        self.elapsed.setText(format_time(second))
        self.total.setText(format_time(self.position.maximum()))

    def _show_cover(self):
        pixmap = self.artwork.get(
            self.item, self.cover_pixels) if self.item else None
        self.cover.set_pixmap(pixmap)


class PlayerBar(PlayerControls):
    """Bar for the bottom of the window."""

    def __init__(self, backend, artwork, account, volume, parent=None):
        super().__init__(backend, artwork, account, volume, parent)
        self.cover.setFixedSize(COVER_SIZE, COVER_SIZE)
        self.volume.setFixedWidth(110)
        song = QVBoxLayout()
        song.addStretch()
        song.addWidget(self.title)
        song.addWidget(self.subtitle)
        song.addStretch()

        buttons = QHBoxLayout()
        buttons.addStretch()
        for button in (self.shuffle_button, self.previous_button,
                       self.play_button, self.next_button,
                       self.repeat_button):
            buttons.addWidget(button)
        buttons.addStretch()
        progress = QHBoxLayout()
        progress.addWidget(self.elapsed)
        progress.addWidget(self.position, 1)
        progress.addWidget(self.total)
        controls = QVBoxLayout()
        controls.addLayout(buttons)
        controls.addLayout(progress)

        layout = QHBoxLayout(self)
        layout.addWidget(self.cover)
        layout.addLayout(song, 2)
        layout.addWidget(self.favorite_button)
        layout.addLayout(controls, 3)
        layout.addWidget(self.mute_button)
        layout.addWidget(self.volume)
        layout.addWidget(self.panel_button)

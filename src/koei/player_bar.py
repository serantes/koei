"""Current song and playback controls."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPainter, QPainterPath, QPalette
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .constants import REPEAT_ALL, REPEAT_NONE, REPEAT_ONE
from .i18n import i18nc
from .utils import format_time, join_details
from .widgets import ElidedLabel, SeekSlider

COVER_SIZE = 72
COVER_RADIUS = 6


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


class PlayerControls(QWidget):
    """Widgets with the current song and the controls, still without layout.

    Signals:
        panel_toggled: The user wants to show or hide the panel of the song.
    """

    panel_toggled = Signal(bool)
    cover_pixels = COVER_SIZE * 2

    def __init__(self, backend, artwork, volume, parent=None):
        super().__init__(parent)
        self.backend = backend
        self.artwork = artwork
        self.item = None
        self.repeat = REPEAT_NONE

        self.cover = Cover()
        self.title = ElidedLabel()
        font = self.title.font()
        font.setBold(True)
        self.title.setFont(font)
        self.subtitle = ElidedLabel()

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

        self.position = SeekSlider(Qt.Orientation.Horizontal)
        self.position.sliderReleased.connect(
            lambda: backend.command("seek", self.position.value()))
        self.elapsed = QLabel(format_time(0))
        self.total = QLabel(format_time(0))

        self.volume = SeekSlider(Qt.Orientation.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(volume)
        self.volume.setToolTip(i18nc("@info:tooltip", "Volume"))
        self.volume.valueChanged.connect(self._on_volume)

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

    def _cycle_repeat(self):
        order = {REPEAT_NONE: REPEAT_ALL, REPEAT_ALL: REPEAT_ONE,
                 REPEAT_ONE: REPEAT_NONE}
        self.backend.command("repeat", order[self.repeat])

    def _on_volume(self, value):
        self.backend.command("volume", value / 100)

    def _on_state(self, state):
        item = state["item"]
        if item != self.item:
            self.item = item
            self.title.set_full_text(item["title"] if item else "")
            self.subtitle.set_full_text(join_details(item) if item else "")
            self._show_cover()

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

        if not self.position.isSliderDown():
            self.position.setRange(0, int(state["duration"]))
            self.position.setValue(int(state["position"]))
        self.elapsed.setText(format_time(state["position"]))
        self._show_total(state)
        if not self.volume.isSliderDown():
            self.volume.blockSignals(True)
            self.volume.setValue(round((state["volume"] or 0) * 100))
            self.volume.blockSignals(False)

    def _show_total(self, state):
        self.total.setText(format_time(state["duration"]))

    def _show_cover(self):
        pixmap = self.artwork.get(
            self.item["artwork"], self.cover_pixels) if self.item else None
        self.cover.set_pixmap(pixmap)


class PlayerBar(PlayerControls):
    """Bar for the bottom of the window."""

    def __init__(self, backend, artwork, volume, parent=None):
        super().__init__(backend, artwork, volume, parent)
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
        layout.addLayout(controls, 3)
        layout.addWidget(self.volume)
        layout.addWidget(self.panel_button)

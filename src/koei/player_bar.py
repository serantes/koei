"""Bar with the current song and the playback controls."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .constants import REPEAT_ALL, REPEAT_NONE, REPEAT_ONE
from .i18n import i18n
from .utils import format_time, join_details
from .widgets import ElidedLabel, SeekSlider

COVER_SIZE = 72


class PlayerBar(QWidget):
    """Current song and playback controls."""

    def __init__(self, backend, artwork, volume, parent=None):
        super().__init__(parent)
        self.backend = backend
        self.artwork = artwork
        self.item = None
        self.repeat = REPEAT_NONE

        self.cover = QLabel()
        self.cover.setFixedSize(COVER_SIZE, COVER_SIZE)
        self.cover.setScaledContents(True)
        self.title = ElidedLabel()
        font = self.title.font()
        font.setBold(True)
        self.title.setFont(font)
        self.subtitle = ElidedLabel()

        icons = QStyle.StandardPixmap
        self.shuffle_button = self._button(
            "media-playlist-shuffle", None, i18n("Shuffle"), "⤮")
        self.shuffle_button.setCheckable(True)
        self.shuffle_button.clicked.connect(
            lambda checked: backend.command("shuffle", checked))
        previous_button = self._button(
            "media-skip-backward", icons.SP_MediaSkipBackward,
            i18n("Previous"))
        previous_button.clicked.connect(lambda: backend.command("previous"))
        self.play_button = self._button(
            "media-playback-start", icons.SP_MediaPlay, i18n("Play"))
        self.play_button.clicked.connect(backend.toggle)
        next_button = self._button(
            "media-skip-forward", icons.SP_MediaSkipForward, i18n("Next"))
        next_button.clicked.connect(lambda: backend.command("next"))
        self.repeat_button = self._button(
            "media-playlist-repeat", None, i18n("Repeat"), "⟳")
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
        self.volume.setFixedWidth(110)
        self.volume.setToolTip(i18n("Volume"))
        self.volume.valueChanged.connect(self._on_volume)

        song = QVBoxLayout()
        song.addStretch()
        song.addWidget(self.title)
        song.addWidget(self.subtitle)
        song.addStretch()

        buttons = QHBoxLayout()
        buttons.addStretch()
        for button in (self.shuffle_button, previous_button, self.play_button,
                       next_button, self.repeat_button):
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
            i18n("Pause") if playing else i18n("Play"))

        self.shuffle_button.setChecked(state["shuffle"])
        self.repeat = state["repeat"]
        self.repeat_button.setChecked(self.repeat != REPEAT_NONE)
        self.repeat_button.setToolTip({
            REPEAT_NONE: i18n("Repeat: off"),
            REPEAT_ONE: i18n("Repeat: one song"),
            REPEAT_ALL: i18n("Repeat: all"),
        }.get(self.repeat, i18n("Repeat")))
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
        self.total.setText(format_time(state["duration"]))
        if not self.volume.isSliderDown():
            self.volume.blockSignals(True)
            self.volume.setValue(round((state["volume"] or 0) * 100))
            self.volume.blockSignals(False)

    def _show_cover(self):
        pixmap = self.artwork.get(
            self.item["artwork"], COVER_SIZE * 2) if self.item else None
        self.cover.setPixmap(pixmap or QPixmap())

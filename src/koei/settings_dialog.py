"""Dialog with the options of the program."""

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QSpinBox,
    QVBoxLayout,
)

from .history import MAX_LIMIT
from .i18n import i18nc


class SettingsDialog(QDialog):
    """Changes how the program starts and closes, and what it remembers."""

    def __init__(
            self, played, searches, lyrics, tray, session, parent=None):
        super().__init__(parent)
        self.setWindowTitle(i18nc("@title:window", "Settings"))
        self.limits = {}
        form = QFormLayout()
        for history, label in (
                (played, i18nc("@label:spinbox", "Played songs to remember:")),
                (searches, i18nc("@label:spinbox", "Searches to remember:"))):
            spin = QSpinBox()
            spin.setRange(0, MAX_LIMIT)
            spin.setSpecialValueText(
                i18nc("@item:inrange no songs or searches", "None")
            )
            spin.setValue(history.limit)
            form.addRow(label, spin)
            self.limits[history] = spin
        self.lyrics = lyrics
        self.online = QCheckBox(
            i18nc("@option:check", "Search for lyrics on the Internet")
        )
        self.online.setToolTip(
            i18nc(
                "@info:tooltip",
                "LRCLIB and NetEase receive the title and the artist of the "
                "songs that you play, while the song panel is visible.",
            )
        )
        self.online.setChecked(lyrics.online)
        form.addRow(self.online)
        self.session = session
        self.keep_queue = QCheckBox(
            i18nc("@option:check", "Save the queue when closing")
        )
        self.keep_queue.setChecked(session.keep_queue)
        form.addRow(self.keep_queue)
        self.resume = QCheckBox(
            i18nc("@option:check", "Continue where you left off")
        )
        self.resume.setToolTip(
            i18nc(
                "@info:tooltip",
                "If the music was playing, it goes on when Koei starts. "
                "Otherwise, it waits for you to press play.",
            )
        )
        self.resume.setChecked(session.resume)
        # Without the queue there is nothing to continue.
        self.resume.setEnabled(session.keep_queue)
        self.keep_queue.toggled.connect(self.resume.setEnabled)
        form.addRow(self.resume)
        self.tray = tray
        self.close_to_tray = QCheckBox(
            i18nc(
                "@option:check",
                "Stay in the system tray when the window is closed",
            )
        )
        self.close_to_tray.setToolTip(
            i18nc(
                "@info:tooltip",
                "The music goes on. To quit, use the menu of the icon or "
                "Ctrl+Q.",
            )
        )
        self.close_to_tray.setChecked(tray.close_to_tray)
        form.addRow(self.close_to_tray)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def accept(self):
        """Apply the options."""
        for history, spin in self.limits.items():
            history.set_limit(spin.value())
        self.lyrics.set_online(self.online.isChecked())
        self.session.set_options(
            self.keep_queue.isChecked(), self.resume.isChecked())
        self.tray.set_close_to_tray(self.close_to_tray.isChecked())
        super().accept()

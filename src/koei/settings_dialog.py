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
from .i18n import i18n


class SettingsDialog(QDialog):
    """Changes the histories, the search of lyrics and the system tray."""

    def __init__(self, played, searches, lyrics, tray, parent=None):
        super().__init__(parent)
        self.setWindowTitle(i18n("Settings"))
        self.limits = {}
        form = QFormLayout()
        for history, label in (
                (played, i18n("Played songs to remember:")),
                (searches, i18n("Searches to remember:"))):
            spin = QSpinBox()
            spin.setRange(0, MAX_LIMIT)
            spin.setSpecialValueText(i18n("None"))
            spin.setValue(history.limit)
            form.addRow(label, spin)
            self.limits[history] = spin
        self.lyrics = lyrics
        self.online = QCheckBox(i18n("Search for lyrics on the Internet"))
        self.online.setToolTip(i18n(
            "LRCLIB and NetEase receive the title and the artist of the "
            "songs that you play, while the song panel is visible."))
        self.online.setChecked(lyrics.online)
        form.addRow(self.online)
        self.tray = tray
        self.close_to_tray = QCheckBox(
            i18n("Stay in the system tray when the window is closed"))
        self.close_to_tray.setToolTip(i18n(
            "The music goes on. To quit, use the menu of the icon or "
            "Ctrl+Q."))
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
        self.tray.set_close_to_tray(self.close_to_tray.isChecked())
        super().accept()

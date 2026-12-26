"""Dialog with the options of the program."""

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QSpinBox,
    QVBoxLayout,
)

from .history import MAX_LIMIT
from .i18n import i18n


class SettingsDialog(QDialog):
    """Changes how many items each history keeps."""

    def __init__(self, played, searches, parent=None):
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
        super().accept()

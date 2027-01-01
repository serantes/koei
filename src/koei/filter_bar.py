"""Bar that filters what the lists show."""

import fnmatch
import re
import unicodedata

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLineEdit,
    QToolButton,
    QWidget,
)

from .constants import HEADER_TYPE
from .i18n import i18nc
from .utils import remove_accents

PLAIN_TEXT = "text"
GLOB_PATTERN = "glob"
REGULAR_EXPRESSION = "regex"

MODE_SETTING = "filter/mode"
CASE_SETTING = "filter/matchCase"

# What an item is filtered by.
FIELDS = ("title", "artist", "album")


def _simplify(text):
    # Composed again, so that a Korean syllable is a single character.
    return unicodedata.normalize("NFC", remove_accents(text))


def text_filter(text, mode, match_case):
    """Return a function that tells whether a name passes a filter.

    The accents are ignored. A glob pattern with wildcards has to match the
    whole name.

    Raises:
        re.error: The regular expression is not valid.
    """
    text = _simplify(text)
    whole = mode == GLOB_PATTERN and any(char in text for char in "*?[")
    if whole:
        text = fnmatch.translate(text)
    elif mode != REGULAR_EXPRESSION:
        text = re.escape(text)
    pattern = re.compile(text, 0 if match_case else re.IGNORECASE)
    find = pattern.fullmatch if whole else pattern.search
    return lambda name: find(_simplify(name)) is not None


def matches_item(find, item):
    """Return whether any of the names of an item passes a text filter."""
    return item["type"] != HEADER_TYPE and any(
        find(item[field]) for field in FIELDS)


class FilterField(QLineEdit):
    """Text field that is cleared with the Escape key."""

    def keyPressEvent(self, event):
        """Clear the text with Escape."""
        if event.key() == Qt.Key.Key_Escape and self.text():
            self.clear()
        else:
            super().keyPressEvent(event)


class FilterBar(QWidget):
    """Text of the filter and its options, which are remembered.

    Signals:
        changed: The filter is another one.
    """

    changed = Signal()

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.field = FilterField()
        self.field.setPlaceholderText(i18nc("@info:placeholder", "Filter…"))
        self.field.setClearButtonEnabled(True)
        self.case_button = QToolButton()
        self.case_button.setCheckable(True)
        self.case_button.setAutoRaise(True)
        self.case_button.setText("Aa")  # Only seen without the icon.
        self.case_button.setIcon(QIcon.fromTheme("format-text-superscript"))
        label = i18nc("@info:tooltip", "Match case")
        self.case_button.setToolTip(label)
        self.case_button.setAccessibleName(label)
        self.case_button.setChecked(settings.value(CASE_SETTING, False, bool))
        self.mode = QComboBox()
        self.mode.addItem(
            i18nc("@item:inlistbox", "Plain Text"), PLAIN_TEXT)
        self.mode.addItem(
            i18nc("@item:inlistbox", "Glob Pattern"), GLOB_PATTERN)
        self.mode.addItem(
            i18nc("@item:inlistbox", "Regular Expression"),
            REGULAR_EXPRESSION)
        saved = self.mode.findData(settings.value(MODE_SETTING, GLOB_PATTERN))
        self.mode.setCurrentIndex(
            saved if saved >= 0 else self.mode.findData(GLOB_PATTERN))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.field, 1)
        layout.addWidget(self.case_button)
        layout.addWidget(self.mode)

        self.field.textChanged.connect(lambda _text: self.changed.emit())
        self.case_button.toggled.connect(self._on_option)
        self.mode.currentIndexChanged.connect(self._on_option)

    def text_filter(self):
        """Return the function that tells which names to show, or None.

        Raises:
            re.error: The regular expression is not valid.
        """
        text = self.field.text()
        return text_filter(
            text, self.mode.currentData(), self.case_button.isChecked()
        ) if text else None

    def _on_option(self, _value):
        self.settings.setValue(MODE_SETTING, self.mode.currentData())
        self.settings.setValue(CASE_SETTING, self.case_button.isChecked())
        if self.field.text():
            self.changed.emit()

"""Window with the manual, in the language of the interface."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QListWidget,
    QListWidgetItem,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
)

from .i18n import SOURCE_LANGUAGE, i18nc, language

MANUAL_DIR = Path(__file__).resolve().parent / "manual"
DOCUMENT_MARGIN = 16


def manual_path():
    """Return the manual for the language of the interface, or in English."""
    path = MANUAL_DIR / f"{language()}.md"
    return path if path.exists() else MANUAL_DIR / f"{SOURCE_LANGUAGE}.md"


class ManualWindow(QDialog):
    """Shows the manual next to the list of its sections."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(i18nc("@title:window", "Koei Manual"))
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint)
        self.resize(900, 680)
        self.text = QTextBrowser()
        self.text.setOpenExternalLinks(True)
        self.text.setMarkdown(manual_path().read_text("utf-8"))
        self.text.document().setDocumentMargin(DOCUMENT_MARGIN)
        self.sections = QListWidget()
        self._add_sections()
        self.sections.currentItemChanged.connect(self._go_to_section)
        self.sections.itemClicked.connect(self._go_to_section)
        splitter = QSplitter()
        splitter.addWidget(self.sections)
        splitter.addWidget(self.text)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([220, 680])
        layout = QVBoxLayout(self)
        layout.addWidget(splitter)

    def _add_sections(self):
        block = self.text.document().begin()
        while block.isValid():
            level = block.blockFormat().headingLevel()
            # The first level is the title of the manual.
            if level > 1:
                item = QListWidgetItem("    " * (level - 2) + block.text())
                item.setData(Qt.ItemDataRole.UserRole, block.blockNumber())
                self.sections.addItem(item)
            block = block.next()

    def _go_to_section(self, item, _previous=None):
        document = self.text.document()
        block = document.findBlockByNumber(
            item.data(Qt.ItemDataRole.UserRole))
        top = document.documentLayout().blockBoundingRect(block).top()
        self.text.verticalScrollBar().setValue(int(top))

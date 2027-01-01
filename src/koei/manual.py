"""Window with the manual, in the language of the interface."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from .filter_bar import FilterField
from .i18n import SOURCE_LANGUAGE, i18nc, language
from .utils import remove_accents

MANUAL_DIR = Path(__file__).resolve().parent / "manual"
DOCUMENT_MARGIN = 16


def manual_path():
    """Return the manual for the language of the interface, or in English."""
    path = MANUAL_DIR / f"{language()}.md"
    return path if path.exists() else MANUAL_DIR / f"{SOURCE_LANGUAGE}.md"


def _simplify(text):
    # Each character is still one, so that its position is the same.
    simple = (remove_accents(char).lower() for char in text)
    return "".join(
        new if len(new) == 1 else char for new, char in zip(simple, text))


class ManualWindow(QDialog):
    """Shows the manual next to its contents, with a search field."""

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle(i18nc("@title:window", "Koei Manual"))
        self.resize(1000, 720)
        self.search = FilterField()
        self.search.setPlaceholderText(
            i18nc("@info:placeholder", "Search the manual, then Enter"))
        self.search.setClearButtonEnabled(True)
        self.search.returnPressed.connect(self.find_next)
        bar = QHBoxLayout()
        bar.addWidget(self.search)
        for label, find in (
            (i18nc("@action:button match", "Previous"), self.find_previous),
            (i18nc("@action:button match", "Next"), self.find_next),
        ):
            button = QPushButton(label)
            # Otherwise, Enter in the field would press it too.
            button.setAutoDefault(False)
            button.clicked.connect(find)
            bar.addWidget(button)

        self.text = QTextBrowser()
        self.text.setOpenExternalLinks(True)
        self.text.setMarkdown(manual_path().read_text("utf-8"))
        self.text.document().setDocumentMargin(DOCUMENT_MARGIN)
        self.sections = QTreeWidget()
        self.sections.setHeaderHidden(True)
        self._add_sections()
        self.sections.currentItemChanged.connect(self._go_to_section)
        self.sections.itemClicked.connect(self._go_to_section)
        splitter = QSplitter()
        splitter.addWidget(self.sections)
        splitter.addWidget(self.text)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([280, 720])

        layout = QVBoxLayout(self)
        layout.addLayout(bar)
        layout.addWidget(splitter)

    def find_next(self):
        """Select the next match, or the first one after the last."""
        self._find(backward=False)

    def find_previous(self):
        """Select the previous match, or the last one before the first."""
        self._find(backward=True)

    def _find(self, backward):
        text = _simplify(self.search.text())
        if not text:
            return
        manual = _simplify(self.text.document().toPlainText())
        cursor = self.text.textCursor()
        if backward:
            start = manual.rfind(text, 0, cursor.selectionStart())
            if start < 0:
                start = manual.rfind(text)
        else:
            start = manual.find(text, cursor.selectionEnd())
            if start < 0:
                start = manual.find(text)
        if start < 0:
            return
        cursor.setPosition(start)
        cursor.setPosition(
            start + len(text), QTextCursor.MoveMode.KeepAnchor)
        view = self.text.viewport().rect()
        is_visible = view.contains(self.text.cursorRect(cursor))
        self.text.setTextCursor(cursor)
        if not is_visible:
            # Not in the last line, so that what follows is seen too.
            self._scroll(view.height() // 3)

    def _scroll(self, top):
        # Move the text until the cursor is at this height of the view.
        bar = self.text.verticalScrollBar()
        bar.setValue(bar.value() + self.text.cursorRect().top() - top)

    def _add_sections(self):
        # The last heading of each level, which contains the next ones.
        parents = [self.sections.invisibleRootItem()]
        block = self.text.document().begin()
        while block.isValid():
            level = block.blockFormat().headingLevel()
            if level:
                del parents[level:]
                item = QTreeWidgetItem(parents[-1], [block.text()])
                item.setData(0, Qt.ItemDataRole.UserRole, block.position())
                parents.append(item)
            block = block.next()
        self.sections.expandToDepth(0)

    def _go_to_section(self, item, _other=None):
        cursor = self.text.textCursor()
        cursor.setPosition(item.data(0, Qt.ItemDataRole.UserRole))
        # The search goes on from here.
        self.text.setTextCursor(cursor)
        self._scroll(0)

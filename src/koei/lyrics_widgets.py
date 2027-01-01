"""Widgets that show, edit and search for lyrics."""

import time

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPropertyAnimation,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QIcon,
    QKeySequence,
    QPainter,
    QPalette,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .i18n import i18nc
from .utils import format_time
from .widgets import ElidedLabel

READING_SECONDS = 5
SCROLL_MS = 400
LINE_MARGIN = 5
LINE_RADIUS = 5
OTHER_LINES_OPACITY = 0.65
CURRENT_LINE_OPACITY = 0.35
# Height at which the line being sung is kept.
CURRENT_LINE_PLACE = 0.4


class LyricsView(QTextEdit):
    """Lyrics that follow the song, if they have times.

    Signals:
        line_clicked: Number of the line that was clicked.
    """

    line_clicked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setFrameShape(QTextEdit.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewport().setAutoFillBackground(False)
        self.lines = []
        self.synced = False
        self.line = -1
        self.read_until = 0
        self.animation = QPropertyAnimation(
            self.verticalScrollBar(), b"value", self)
        self.animation.setDuration(SCROLL_MS)
        self.animation.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self.verticalScrollBar().actionTriggered.connect(
            lambda _action: self._pause())

    def set_lyrics(self, lines, synced):
        """Show other lyrics, or the same ones in other letters."""
        if (lines, synced) == (self.lines, self.synced):
            return
        self.lines, self.synced = lines, synced
        self.line = -1
        self.read_until = 0
        self.animation.stop()
        self._write()
        self.verticalScrollBar().setValue(0)

    def set_line(self, line):
        """Highlight the line being sung and scroll to it."""
        self.line = line if self.synced else -1
        self._highlight()
        if self.line >= 0 and time.monotonic() >= self.read_until:
            self._scroll_to_line()

    def paintEvent(self, event):
        """Draw the background of the line being sung under the text."""
        if self.line >= 0:
            rect = self.document().documentLayout().blockBoundingRect(
                self.document().findBlockByNumber(self.line))
            rect.translate(0, -self.verticalScrollBar().value())
            rect.setLeft(0)
            rect.setRight(self.viewport().width())
            colour = self.palette().color(QPalette.ColorRole.Highlight)
            colour.setAlphaF(CURRENT_LINE_OPACITY)
            painter = QPainter(self.viewport())
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(colour)
            # The rectangle has no margins of its own.
            painter.drawRoundedRect(
                rect.adjusted(0, -LINE_MARGIN / 2, 0, LINE_MARGIN / 2),
                LINE_RADIUS, LINE_RADIUS)
            painter.end()
        super().paintEvent(event)

    def wheelEvent(self, event):
        """Stop following the song for a while."""
        self._pause()
        super().wheelEvent(event)

    def mouseReleaseEvent(self, event):
        """Tell which line was clicked, unless some text was selected."""
        super().mouseReleaseEvent(event)
        if (self.synced and event.button() == Qt.MouseButton.LeftButton
                and not self.textCursor().hasSelection()):
            self.read_until = 0
            self.line_clicked.emit(self.cursorForPosition(
                event.position().toPoint()).blockNumber())

    def resizeEvent(self, event):
        """Keep the line being sung in its place."""
        super().resizeEvent(event)
        if self.line >= 0 and time.monotonic() >= self.read_until:
            self._scroll_to_line(animated=False)

    def changeEvent(self, event):
        """Use the colours of the new theme."""
        super().changeEvent(event)
        if event.type() == event.Type.PaletteChange and self.lines:
            self._write()

    def _pause(self):
        self.animation.stop()
        self.read_until = time.monotonic() + READING_SECONDS

    def _write(self):
        colour = self.palette().color(QPalette.ColorRole.Text)
        if self.synced:
            colour.setAlphaF(OTHER_LINES_OPACITY)
        characters = QTextCharFormat()
        characters.setForeground(colour)
        block = QTextBlockFormat()
        if self.synced:
            block.setTopMargin(LINE_MARGIN)
            block.setBottomMargin(LINE_MARGIN)
        self.clear()
        cursor = QTextCursor(self.document())
        cursor.setBlockFormat(block)
        for number, line in enumerate(self.lines):
            if number:
                cursor.insertBlock(block)
            if self.synced and not line:
                line = "♪"
            # The translation of a line is in the same block.
            cursor.insertText(line.replace("\n", "\u2028"), characters)
        self._highlight()

    def _line_cursor(self):
        return QTextCursor(self.document().findBlockByNumber(self.line))

    def _highlight(self):
        if self.line < 0:
            self.setExtraSelections([])
            self.viewport().update()
            return
        selection = QTextEdit.ExtraSelection()
        selection.cursor = self._line_cursor()
        selection.cursor.movePosition(
            QTextCursor.MoveOperation.EndOfBlock,
            QTextCursor.MoveMode.KeepAnchor)
        selection.format.setForeground(
            self.palette().color(QPalette.ColorRole.Text))
        self.setExtraSelections([selection])
        self.viewport().update()

    def _scroll_to_line(self, animated=True):
        bar = self.verticalScrollBar()
        top = self.cursorRect(self._line_cursor()).top() + bar.value()
        target = int(top - self.viewport().height() * CURRENT_LINE_PLACE)
        target = min(max(target, bar.minimum()), bar.maximum())
        self.animation.stop()
        if animated and self.isVisible():
            self.animation.setStartValue(bar.value())
            self.animation.setEndValue(target)
            self.animation.start()
        else:
            bar.setValue(target)


def error_label():
    """Return a hidden label for errors."""
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.hide()
    return label


def show_error(label, text):
    """Show an error, or hide the label if there is none."""
    label.setText(text)
    label.setVisible(bool(text))


class LyricsEditor(QWidget):
    """Editor of the lyrics of a song.

    They belong to the song that was playing when it was opened, even if
    another one starts in the meantime.

    Signals:
        closed: The lyrics were saved or the user has given up.
    """

    closed = Signal()

    def __init__(self, lyrics, parent=None):
        super().__init__(parent)
        self.lyrics = lyrics
        self.song = None
        self.original = ""
        self.title = ElidedLabel()
        save_button = QPushButton(
            QIcon.fromTheme("document-save"), i18nc("@action:button", "Save"))
        save_button.clicked.connect(self.save)
        cancel_button = QPushButton(
            QIcon.fromTheme("dialog-cancel"), i18nc("@action:button", "Cancel")
        )
        cancel_button.clicked.connect(self.cancel)
        self.error = error_label()
        self.edit = QPlainTextEdit()
        self.edit.setTabChangesFocus(True)
        self.edit.setPlaceholderText(
            i18nc(
                "@info:placeholder",
                "Write or paste the lyrics here. Lines that start with their "
                "time, such as [01:23.45], follow the song.\n\nIf there is no "
                "text, the lyrics are searched for again.",
            )
        )
        buttons = QHBoxLayout()
        buttons.addWidget(self.title, 1)
        buttons.addWidget(save_button)
        buttons.addWidget(cancel_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(buttons)
        layout.addWidget(self.error)
        layout.addWidget(self.edit, 1)

    def event(self, event):
        """Keep the key that saves, which the window uses for the queue."""
        if (event.type() == QEvent.Type.ShortcutOverride
                and event.matches(QKeySequence.StandardKey.Save)):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        """Save the lyrics with the usual key."""
        if event.matches(QKeySequence.StandardKey.Save):
            self.save()
        else:
            super().keyPressEvent(event)

    def open(self):
        """Edit the lyrics of the current song."""
        self.song = self.lyrics.song
        self.title.set_full_text(self.song["title"])
        show_error(self.error, "")
        self.edit.setPlainText(self.lyrics.text)
        self.original = self.edit.toPlainText()
        self.edit.setFocus()

    def cancel(self):
        """Close the editor, unless the user wants to keep the changes."""
        if self.edit.toPlainText() != self.original:
            answer = QMessageBox.question(
                self, i18nc("@title:window", "Discard Changes"),
                i18nc("@info", "The lyrics of “%1” have changes that are not "
                      "saved. Do you want to discard them?",
                      self.song["title"]))
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.closed.emit()

    def save(self):
        """Save the text; without any, forget what was saved."""
        error = self.lyrics.save(self.song, self.edit.toPlainText())
        if error:
            show_error(
                self.error,
                i18nc("@info", "The lyrics could not be saved: %1", error),
            )
        else:
            self.closed.emit()


class SongPicker(QWidget):
    """Search for a song that has another name in the online services.

    The one that is chosen is kept, and its title and artist are used from
    then on for the song that was playing when this was opened.

    Signals:
        closed: A song was chosen or the user has given up.
    """

    closed = Signal()

    def __init__(self, lyrics, parent=None):
        super().__init__(parent)
        self.lyrics = lyrics
        self.song = None
        self.songs = []
        self.search_id = 0
        self.title = ElidedLabel()
        cancel_button = QPushButton(
            QIcon.fromTheme("dialog-cancel"), i18nc("@action:button", "Cancel")
        )
        cancel_button.clicked.connect(self.closed)
        self.words = QLineEdit()
        self.words.setPlaceholderText(
            i18nc("@info:placeholder", "Artist and title")
        )
        self.words.returnPressed.connect(self.search)
        search_button = QPushButton(
            QIcon.fromTheme("edit-find"), i18nc("@action:button", "Search"))
        search_button.clicked.connect(self.search)
        self.note = QLabel(
            i18nc(
                "@info",
                "The lyrics that you have saved for this song are shown "
                "instead of the ones that you choose here. To remove them, "
                "press Edit and delete the text.",
            )
        )
        self.note.setWordWrap(True)
        self.error = error_label()
        self.list = QTreeWidget()
        self.list.setHeaderLabels(
            [
                i18nc("@title:column", "Artist"),
                i18nc("@title:column", "Title"),
                i18nc("@title:column", "Length"),
                i18nc("@title:column", "Lyrics"),
                i18nc("@title:column", "Server"),
            ]
        )
        self.list.setRootIsDecorated(False)
        header = self.list.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        for column in (0, 1):
            header.setSectionResizeMode(
                column, QHeaderView.ResizeMode.Stretch)
        self.list.itemClicked.connect(self._choose)
        self.list.itemActivated.connect(self._choose)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.forget_button = QPushButton(
            QIcon.fromTheme("edit-undo"),
            i18nc("@action:button", "Forget choice"),
        )
        self.forget_button.setToolTip(
            i18nc("@info:tooltip", "Search for the song by its own name again")
        )
        self.forget_button.clicked.connect(lambda: self._save(None))

        top = QHBoxLayout()
        top.addWidget(self.title, 1)
        top.addWidget(cancel_button)
        search = QHBoxLayout()
        search.addWidget(self.words, 1)
        search.addWidget(search_button)
        bottom = QHBoxLayout()
        bottom.addWidget(self.status, 1)
        bottom.addWidget(self.forget_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(top)
        layout.addLayout(search)
        layout.addWidget(self.note)
        layout.addWidget(self.error)
        layout.addWidget(self.list, 1)
        layout.addLayout(bottom)

    def open(self):
        """Search for the current song."""
        self.song = self.lyrics.song
        choice = self.lyrics.choice
        self.title.set_full_text(
            i18nc("@title", "Choose the song for “%1”", self.song["title"]))
        self.note.setVisible(bool(self.lyrics.saved_text))
        self.forget_button.setVisible(bool(choice))
        artist, title = (
            (choice["artist"], choice["title"]) if choice
            else (self.song["artists"], self.song["title"]))
        self.words.setText(f"{artist} {title}".strip())
        self.words.setFocus()
        self.words.selectAll()
        self.search()

    def search(self):
        """Search for the words that the user has written."""
        words = self.words.text().strip()
        self.search_id += 1
        search_id = self.search_id
        self.list.clear()
        self.songs = []
        show_error(self.error, "")
        self.status.setText(
            i18nc("@info:status", "Searching…") if words else ""
        )
        if not words:
            return

        def on_songs(result, error):
            if search_id != self.search_id:
                return
            self.songs, errors = result or ([], [])
            error = error or "; ".join(errors)
            if error:
                show_error(
                    self.error, i18nc("@info", "The search failed: %1", error)
                )
            self._show_songs()

        self.lyrics.search_songs(words, on_songs)

    def _show_songs(self):
        chosen = self.lyrics.choice or {}
        for song in self.songs:
            length = format_time(song["length"]) if song["length"] else ""
            contents = {
                True: i18nc("@item kind of lyrics", "Synchronized"),
                False: i18nc("@item kind of lyrics", "Plain"),
                None: "?",
            }[song["synced"]]
            row = QTreeWidgetItem([
                song["artist"], song["title"], length, contents,
                song["source_name"]])
            details = " · ".join(filter(None, (
                song["title"], song["artist"], song["album"], length,
                song["source_name"])))
            is_chosen = (song["source"], song["id"]) == (
                chosen.get("source"), chosen.get("id"))
            for column in range(row.columnCount()):
                row.setToolTip(column, details)
                font = row.font(column)
                font.setBold(is_chosen)
                row.setFont(column, font)
            self.list.addTopLevelItem(row)
        self.status.setText(
            i18nc("@info:status", "Click on the song to use it from now on.")
            if self.songs
            else i18nc(
                "@info:status",
                "No songs found. Try with fewer words, or with the "
                "title in its original language.",
            )
        )

    def _choose(self, row, _column):
        self._save(self.songs[self.list.indexOfTopLevelItem(row)])

    def _save(self, choice):
        # With lyrics written by the user, the note already explains it.
        if self.note.isHidden() and self.lyrics.has_found(self.song):
            answer = QMessageBox.question(
                self, i18nc("@title:window", "Replace Lyrics"),
                i18nc(
                    "@info",
                    "The lyrics will be downloaded again and will replace the "
                    "ones that “%1” has now. You can go back to these with "
                    "Restore previous lyrics. Do you want to continue?",
                    self.song["title"]))
            if answer != QMessageBox.StandardButton.Yes:
                return
        error = self.lyrics.save_choice(self.song, choice)
        if error:
            show_error(
                self.error,
                i18nc("@info", "The choice could not be saved: %1", error),
            )
        else:
            self.search_id += 1
            self.closed.emit()

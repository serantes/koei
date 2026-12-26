"""Delegate and small widgets of the interface."""

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QComboBox,
    QLabel,
    QLineEdit,
    QSizePolicy,
    QSlider,
    QStyle,
    QStyledItemDelegate,
)

from .constants import SONG_TYPES
from .utils import format_time, join_details

ROW_HEIGHT = 56
THUMBNAIL_SIZE = 44


class ItemDelegate(QStyledItemDelegate):
    """Draws an item with artwork, two lines of text and its duration."""

    def __init__(self, artwork, parent=None):
        super().__init__(parent)
        self.artwork = artwork
        self.current_id = ""

    def sizeHint(self, _option, _index):
        """Return the fixed size of a row."""
        return QSize(200, ROW_HEIGHT)

    def paint(self, painter, option, index):
        """Draw one row."""
        item = index.data(Qt.ItemDataRole.UserRole)
        painter.save()
        style = option.widget.style()
        style.drawPrimitive(
            QStyle.PrimitiveElement.PE_PanelItemViewItem, option, painter,
            option.widget)

        selected = option.state & QStyle.StateFlag.State_Selected
        role = (QPalette.ColorRole.HighlightedText if selected
                else QPalette.ColorRole.Text)
        is_song = item["type"] in SONG_TYPES
        group = (QPalette.ColorGroup.Disabled
                 if is_song and not item["playable"]
                 else QPalette.ColorGroup.Active)
        margin = (ROW_HEIGHT - THUMBNAIL_SIZE) // 2
        rect = option.rect.adjusted(margin, margin, -margin, -margin)

        cover = QRect(rect.topLeft(), QSize(THUMBNAIL_SIZE, THUMBNAIL_SIZE))
        pixmap = self.artwork.get(item["artwork"], THUMBNAIL_SIZE * 2)
        if pixmap:
            painter.setRenderHint(
                painter.RenderHint.SmoothPixmapTransform, True)
            painter.drawPixmap(cover, pixmap)
        else:
            painter.fillRect(
                cover, option.palette.color(QPalette.ColorRole.Midlight))

        right = rect.right()
        painter.setPen(option.palette.color(group, role))
        if item["duration"]:
            text = format_time(item["duration"])
            width = painter.fontMetrics().horizontalAdvance(text)
            painter.drawText(
                rect, Qt.AlignmentFlag.AlignRight
                | Qt.AlignmentFlag.AlignVCenter, text)
            right -= width + 2 * margin

        left = cover.right() + 2 * margin
        width = right - left
        half = rect.height() // 2
        font = painter.font()
        font.setBold(item["id"] == self.current_id)
        painter.setFont(font)
        self._draw_line(
            painter, QRect(left, rect.top(), width, half), item["title"])
        font.setBold(False)
        painter.setFont(font)
        painter.setOpacity(0.7)
        self._draw_line(
            painter, QRect(left, rect.top() + half, width, half),
            join_details(item))
        painter.restore()

    @staticmethod
    def _draw_line(painter, rect, text):
        elided = painter.fontMetrics().elidedText(
            text, Qt.TextElideMode.ElideRight, rect.width())
        painter.drawText(rect, Qt.AlignmentFlag.AlignVCenter, elided)


class SeekSlider(QSlider):
    """Horizontal slider that jumps to the point that is clicked."""

    def mousePressEvent(self, event):
        """Move the handle under the pointer before the drag starts."""
        if event.button() == Qt.MouseButton.LeftButton:
            self.setValue(QStyle.sliderValueFromPosition(
                self.minimum(), self.maximum(),
                int(event.position().x()), self.width()))
        super().mousePressEvent(event)


class SearchField(QLineEdit):
    """Text field that keeps the Enter key for itself.

    QComboBox reacts to the key too, and would repeat the search.

    Signals:
        submitted: Enter was pressed.
    """

    submitted = Signal()

    def keyPressEvent(self, event):
        """Report the Enter key instead of passing it on."""
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.submitted.emit()
        else:
            super().keyPressEvent(event)


class SearchBox(QComboBox):
    """Search field with the previous searches in its drop-down list."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setLineEdit(SearchField())
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.setCompleter(None)

    def set_terms(self, terms):
        """Replace the list, keeping the text of the field."""
        text = self.currentText()
        self.blockSignals(True)
        self.clear()
        self.addItems(terms)
        self.setCurrentIndex(-1)
        self.setEditText(text)
        self.blockSignals(False)

    def wheelEvent(self, event):
        """Ignore the wheel, which would search each term it passes."""
        event.ignore()

    def keyPressEvent(self, event):
        """Open the list with the arrows instead of searching each term."""
        if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            if self.count():
                self.showPopup()
            return
        super().keyPressEvent(event)


class ElidedLabel(QLabel):
    """Label that shortens its text instead of widening the window."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.full_text = ""
        self.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setTextFormat(Qt.TextFormat.PlainText)

    def set_full_text(self, text):
        """Set the text, which is shortened to the available width."""
        self.full_text = text
        self.setToolTip(text)
        self._elide()

    def resizeEvent(self, event):
        """Fit the text to the new width."""
        super().resizeEvent(event)
        self._elide()

    def _elide(self):
        self.setText(self.fontMetrics().elidedText(
            self.full_text, Qt.TextElideMode.ElideRight, self.width()))

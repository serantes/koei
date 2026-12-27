"""Delegate and small widgets of the interface."""

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QLabel,
    QLineEdit,
    QListView,
    QSizePolicy,
    QSlider,
    QStyle,
    QStyledItemDelegate,
)

from .constants import PLAYING_SONG_TYPE, SONG_TYPES
from .utils import format_time, join_details, song_numbers

ROW_HEIGHT = 56
THUMBNAIL_SIZE = 44
CURRENT_BAR_WIDTH = 4
CURRENT_OPACITY = 0.25
# Colours of the song that is playing: the green and the orange of Breeze.
CURRENT_COLOURS = (QColor("#27ae60"), QColor("#f67400"))


def current_colour(palette):
    """Return the colour of the song that is playing.

    The selection has the colour that the user has chosen for the desktop, so
    this is the one that looks less like it.
    """
    hue = palette.color(QPalette.ColorRole.Highlight).hslHue()
    if hue < 0:
        return CURRENT_COLOURS[0]  # The selection is grey.

    def distance(colour):
        gap = abs(colour.hslHue() - hue)
        return min(gap, 360 - gap)

    return max(CURRENT_COLOURS, key=distance)


class ItemDelegate(QStyledItemDelegate):
    """Draws an item with artwork, two lines of text and its duration."""

    def __init__(self, artwork, parent=None):
        super().__init__(parent)
        self.artwork = artwork
        self.current_id = ""
        self.current_row = None
        # Only the queue shows the years of the albums.
        self.album_years = None

    def is_current(self, index):
        """Return whether a row is the song being played.

        The queue may have a song several times, so its row is known. In the
        other lists, current_row is None and the song is found by its id.
        """
        if self.current_row is not None:
            return index.row() == self.current_row
        return bool(self.current_id) and self.current_id == index.data(
            Qt.ItemDataRole.UserRole)["id"]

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

        current = self.is_current(index)
        selected = option.state & QStyle.StateFlag.State_Selected
        if current:
            colour = current_colour(option.palette)
            if not selected:
                painter.setOpacity(CURRENT_OPACITY)
                painter.fillRect(option.rect, colour)
                painter.setOpacity(1)
            painter.fillRect(
                QRect(option.rect.topLeft(),
                      QSize(CURRENT_BAR_WIDTH, option.rect.height())), colour)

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
        font.setBold(current)
        painter.setFont(font)
        self._draw_line(
            painter, QRect(left, rect.top(), width, half),
            f"▶ {item['title']}" if current else item["title"])
        font.setBold(False)
        painter.setFont(font)
        painter.setOpacity(0.7)
        second = QRect(left, rect.top() + half, width, half)
        details = join_details(item)
        if item["type"] in (PLAYING_SONG_TYPE, *SONG_TYPES):
            # The year and the numbers are always seen, even if the names do
            # not fit.
            numbers = song_numbers(item)
            if details and numbers:
                numbers = f" · {numbers}"
            year = self.album_years and self.album_years.year(item)
            if year:
                numbers = f" ({year}){numbers}"
            metrics = painter.fontMetrics()
            space = max(width - metrics.horizontalAdvance(numbers), 0)
            details = metrics.elidedText(
                details, Qt.TextElideMode.ElideRight, space) + numbers
        self._draw_line(painter, second, details)
        painter.restore()

    @staticmethod
    def _draw_line(painter, rect, text):
        elided = painter.fontMetrics().elidedText(
            text, Qt.TextElideMode.ElideRight, rect.width())
        painter.drawText(rect, Qt.AlignmentFlag.AlignVCenter, elided)


class ItemList(QListView):
    """List of items, whose rows can be dragged if the model allows it.

    Signals:
        rows_dropped: Rows that were dragged and the row before which they
            were dropped.
    """

    rows_dropped = Signal(list, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.accept = None
        self.setUniformItemSizes(True)
        self.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDropIndicatorShown(True)

    def is_row_visible(self, row):
        """Return whether a whole row can be seen without scrolling."""
        rect = self.visualRect(self.model().index(row))
        return rect.isValid() and (
            rect.top() >= 0 and rect.bottom() < self.viewport().height())

    def show_row(self, row):
        """Scroll to a row, unless it can already be seen."""
        index = self.model().index(row)
        if index.isValid() and not self.is_row_visible(row):
            self.scrollTo(index, self.ScrollHint.PositionAtCenter)

    def set_filter(self, accept):
        """Hide the rows whose item is not accepted, also the future ones.

        The rows keep their numbers, which are the positions of the queue.

        Args:
            accept: Function that receives an item, or None to show them all.
        """
        # The hidden rows must not be selected when they are shown again.
        selected = self.selected_rows()
        self.accept = accept
        self._filter_rows(range(self.model().rowCount()))
        self.select_rows(
            [row for row in selected if not self.isRowHidden(row)])

    def _filter_rows(self, rows):
        for row in rows:
            hidden = self.accept is not None and not self.accept(
                self.model().items[row])
            if hidden != self.isRowHidden(row):
                self.setRowHidden(row, hidden)

    def reset(self):
        """Filter the new rows, which are all shown at first."""
        super().reset()
        if self.accept:
            self._filter_rows(range(self.model().rowCount()))

    def rowsInserted(self, parent, start, end):
        """Filter the rows that are added."""
        super().rowsInserted(parent, start, end)
        if self.accept:
            self._filter_rows(range(start, end + 1))

    def is_at_end(self):
        """Return whether there is nothing below what is seen."""
        self.executeDelayedItemsLayout()
        bar = self.verticalScrollBar()
        return bar.value() >= bar.maximum()

    def visible_rows(self):
        """Return the rows that the filter does not hide."""
        return [row for row in range(self.model().rowCount())
                if not self.isRowHidden(row)]

    def selected_rows(self):
        """Return the selected rows, in order, without the hidden ones."""
        return sorted(index.row() for index in self.selectedIndexes())

    def select_rows(self, rows):
        """Select only the given rows."""
        selection = self.selectionModel()
        flags = selection.SelectionFlag
        selection.clear()
        for row in rows:
            index = self.model().index(row)
            selection.select(index, flags.Select)
        if rows:
            selection.setCurrentIndex(
                self.model().index(rows[0]), flags.NoUpdate)

    def dropEvent(self, event):
        """Report the move instead of letting the view change the model."""
        if event.source() is not self:
            event.ignore()
            return
        point = event.position().toPoint()
        index = self.indexAt(point)
        target = index.row() if index.isValid() else self.model().rowCount()
        if index.isValid() and (
                point.y() > self.visualRect(index).center().y()):
            target += 1
        # With a move, the view would then remove the dragged rows.
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        self.stopAutoScroll()
        self.setState(QAbstractItemView.State.NoState)
        self.viewport().update()
        self.rows_dropped.emit(self.selected_rows(), target)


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

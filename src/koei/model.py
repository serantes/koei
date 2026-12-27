"""List model of songs, albums and playlists."""

from PySide6.QtCore import (
    QAbstractListModel,
    QMimeData,
    QModelIndex,
    Qt,
    Signal,
)

from .discs import learn_discs
from .fetch import fetch_all, following_request
from .i18n import i18nc

# Pages without any accepted item after which the search ends.
MAX_EMPTY_PAGES = 8
ROWS_MIME_TYPE = "application/x-koei-rows"


class ItemModel(QAbstractListModel):
    """Songs, albums or playlists; asks for more as the list is scrolled."""

    status_changed = Signal(str)

    def __init__(self, backend, parent=None):
        super().__init__(parent)
        self.backend = backend
        self.items = []
        self.next_request = None
        self.accept = None
        self.empty_pages = 0
        self.loading = False
        self.generation = 0
        self.movable = False

    def rowCount(self, parent=QModelIndex()):
        """Return the number of items loaded so far."""
        return 0 if parent.isValid() else len(self.items)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        """Return the title, or the whole item for the delegate."""
        if not index.isValid():
            return None
        item = self.items[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return item["title"]
        if role == Qt.ItemDataRole.UserRole:
            return item
        return None

    def flags(self, index):
        """Let the rows be dragged between others, if they can be moved."""
        flags = super().flags(index)
        if self.movable:
            flags |= (Qt.ItemFlag.ItemIsDragEnabled if index.isValid()
                      else Qt.ItemFlag.ItemIsDropEnabled)
        return flags

    def supportedDropActions(self):
        """Rows are moved, never copied."""
        return Qt.DropAction.MoveAction

    def mimeTypes(self):
        """Return the type of the dragged rows."""
        return [ROWS_MIME_TYPE]

    def mimeData(self, _indexes):
        """Return a mark; the view knows which rows are being dragged."""
        data = QMimeData()
        data.setData(ROWS_MIME_TYPE, b"")
        return data

    def set_items(self, items, empty_text="", movable=False):
        """Show a fixed list of items, or a text if there are none."""
        learn_discs(items)
        self._reset(items, None)
        self.movable = movable
        self.status_changed.emit("" if items else empty_text)

    def load(self, path, params, accept=None, arrange=None):
        """Show the items returned by an API request.

        Args:
            path: Path of the request.
            params: Parameters of the request.
            accept: Function that tells whether to show an item, or None to
                show all of them.
            arrange: Function that returns the items in the order in which
                they are shown. It needs them all, so they are requested
                before showing any.
        """
        if arrange:
            self._load_all(path, params, arrange)
            return
        self._reset([], (path, params))
        self.accept = accept
        self.fetchMore()

    def canFetchMore(self, _parent=QModelIndex()):
        """Return whether there are items still to be requested."""
        return self.next_request is not None and not self.loading

    def fetchMore(self, _parent=QModelIndex()):
        """Request the next group of items."""
        if not self.canFetchMore():
            return
        self.loading = True
        if not self.items:
            self.status_changed.emit(i18nc("@info:status", "Loading…"))
        path, params = self.next_request
        generation = self.generation
        self.backend.request(
            path, params,
            lambda reply: self._on_reply(generation, params, reply))

    def _load_all(self, path, params, arrange):
        self._reset([], None)
        self.status_changed.emit(i18nc("@info:status", "Loading…"))
        generation = self.generation

        def on_reply(items, error):
            if generation != self.generation:
                return
            if error:
                self.status_changed.emit(
                    i18nc("@info:status", "Could not load: %1", error)
                )
                return
            self.set_items(arrange(items), i18nc("@info", "No results."))

        fetch_all(self.backend, path, params, on_reply)

    def _reset(self, items, next_request):
        self.beginResetModel()
        self.generation += 1
        self.items = items
        self.next_request = next_request
        self.accept = None
        self.empty_pages = 0
        self.loading = False
        self.movable = False
        self.endResetModel()

    def _on_reply(self, generation, params, reply):
        if generation != self.generation:
            return
        self.loading = False
        self.next_request = None
        if "error" in reply:
            self.status_changed.emit(
                i18nc("@info:status", "Could not load: %1", reply["error"]))
            return
        items = reply["items"]
        learn_discs(items)
        if self.accept:
            items = [item for item in items if self.accept(item)]
        if items:
            first = len(self.items)
            self.beginInsertRows(
                QModelIndex(), first, first + len(items) - 1)
            self.items.extend(items)
            self.endInsertRows()
        self.next_request = following_request(reply, params)
        self.empty_pages = 0 if items else self.empty_pages + 1
        if self.next_request and not items:
            # The view only asks for more when it receives something.
            if self.empty_pages < MAX_EMPTY_PAGES:
                self.fetchMore()
                return
            self.next_request = None
        self.status_changed.emit(
            "" if self.items else i18nc("@info:status", "No results.")
        )

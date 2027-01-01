"""List model of songs, albums and playlists."""

from PySide6.QtCore import (
    QAbstractListModel,
    QMimeData,
    QModelIndex,
    Qt,
    QTimer,
    Signal,
)

from .constants import HEADER_TYPE
from .discs import learn_discs
from .fetch import fetch_all, following_request
from .i18n import i18nc

# Pages without any accepted item after which the search ends.
MAX_EMPTY_PAGES = 8
# Wait before asking again for a page that has failed. It doubles each time,
# and after some failures it is only asked for when the user scrolls.
RETRY_MS = 10000
MAX_RETRIES = 5
ROWS_MIME_TYPE = "application/x-koei-rows"
# What a list needs to be shown again, and to go on loading it.
CONTENTS = (
    "items", "source", "next_request", "accept", "patience", "empty_pages",
    "rejected", "best", "leading_ids", "notice", "status", "has_failed",
    "was_loading")
# Status of the requests with wrong parameters.
BAD_REQUEST = "400"


class ItemModel(QAbstractListModel):
    """Songs, albums or playlists; asks for more as the list is scrolled.

    Attributes:
        source: Arguments with which the items were loaded, or None if they
            were already known.
        status: What is happening, or "" if the items are shown.
        has_failed: Whether the last request has failed.
        notice: What the user has to know about the items, or "".

    Signals:
        status_changed: The status is another one.
        sorts_changed: Orders in which Apple can give the list, which may be
            none, and the name of the current one.
        can_retry: The page that failed can be asked for again.
    """

    status_changed = Signal(str)
    sorts_changed = Signal(list, str)
    can_retry = Signal()

    def __init__(self, backend, parent=None):
        super().__init__(parent)
        self.backend = backend
        self.items = []
        self.source = None
        self.status = ""
        self.has_failed = False
        self.next_request = None
        self.accept = None
        self.patience = 0
        self.empty_pages = 0
        # Results of a search that are not what the user asks for, the first
        # of all the results, and the items that are shown before them.
        self.rejected = []
        self.best = None
        self.leading_ids = set()
        self.notice = ""
        self.loading = False
        # Whether it was being loaded when its contents were kept.
        self.was_loading = False
        self.generation = 0
        self.movable = False
        self.failures = 0
        self.retry_timer = QTimer(self, singleShot=True)
        self.retry_timer.timeout.connect(self._on_retry)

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
        if (index.isValid()
                and self.items[index.row()]["type"] == HEADER_TYPE):
            # It only leads to the other items of the group.
            return (Qt.ItemFlag.ItemIsEnabled
                    if self.items[index.row()]["hasMore"]
                    else Qt.ItemFlag.NoItemFlags)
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

    def set_items(self, items, empty_text="", movable=False, source=None):
        """Show a fixed list of items, or a text if there are none.

        Args:
            items: What to show.
            empty_text: Text for the user if there are no items.
            movable: Whether the rows can be dragged.
            source: Arguments with which the items were loaded, if they were.
        """
        learn_discs(items)
        self._reset(items)
        self.source = source
        self.movable = movable
        self._tell("" if items else empty_text)

    def load(self, path, params, accept=None, arrange=None, limit=None,
             long_notice="", find_first=None, patience=MAX_EMPTY_PAGES,
             fallback=None):
        """Show the items returned by an API request.

        Args:
            path: Path of the request.
            params: Parameters of the request.
            accept: SearchFilter that tells which results of a search to show,
                or None to show all of them.
            arrange: Function that returns the items in the order in which
                they are shown. It needs them all, so they are requested
                before showing any.
            limit: Number of items that are enough for that function, or None
                if it needs them all.
            long_notice: What the user has to know if there are more items
                than the limit. Then they are shown as Apple gives them, and
                the others are requested as the list is scrolled.
            find_first: Function that looks for items to show before the
                others. It receives the function to which it gives them.
            patience: Pages without any accepted item after which they are all
                shown, with a notice.
            fallback: Parameters with which it is asked for again if Apple
                does not accept the others, or None.
        """
        self._reset([])
        self.source = path, params, {
            "accept": accept, "arrange": arrange, "limit": limit,
            "long_notice": long_notice, "find_first": find_first,
            "patience": patience, "fallback": fallback}
        if arrange:
            self._load_all(path, params, arrange, limit, long_notice)
            return
        self.next_request = path, params
        self.accept = accept
        self.patience = patience
        if find_first:
            self.loading = True
            self._tell(i18nc("@info:status", "Loading…"))
            generation = self.generation
            find_first(lambda items: self._on_first(generation, items))
            return
        self.fetchMore()

    def reload(self):
        """Ask again for the whole list, if it is not a fixed one."""
        if self.source:
            path, params, options = self.source
            self.load(path, params, **options)

    def retry(self):
        """Ask again for what has failed, without waiting any longer."""
        if not self.next_request:
            self.reload()
            return
        self.retry_timer.stop()
        self._tell(i18nc("@info:status", "Loading…"))
        self.fetchMore()

    def contents(self):
        """Return the list as it is now, for restore()."""
        self.was_loading = self.loading
        return {name: getattr(self, name) for name in CONTENTS}

    def restore(self, contents):
        """Show a list as it was, without asking for it again."""
        self._reset(contents["items"])
        for name, value in contents.items():
            setattr(self, name, value)
        if not self.items and (self.was_loading or self.has_failed):
            self.reload()
            return
        self.status_changed.emit(self.status)

    def canFetchMore(self, _parent=QModelIndex()):
        """Return whether there are items that can be requested now."""
        return (self.next_request is not None and not self.loading
                and not self.retry_timer.isActive())

    def fetchMore(self, _parent=QModelIndex()):
        """Request the next group of items."""
        if not self.canFetchMore():
            return
        self.loading = True
        self.has_failed = False
        if not self.items:
            self._tell(i18nc("@info:status", "Loading…"))
        path, params = self.next_request
        generation = self.generation
        self.backend.request(
            path, params,
            lambda reply: self._on_reply(generation, params, reply))

    def _load_all(self, path, params, arrange, limit, long_notice):
        self.loading = True
        self._tell(i18nc("@info:status", "Loading…"))
        generation, source = self.generation, self.source

        def on_reply(items, error, rest):
            if generation != self.generation:
                return
            self.loading = False
            if error:
                self._fail(error)
            elif rest and long_notice:
                self._reset(items)
                self.source = source
                self.next_request = rest
                self.notice = long_notice
                self._tell("")
            else:
                self.set_items(
                    arrange(items), i18nc("@info", "No results."),
                    source=source)

        fetch_all(self.backend, path, params, on_reply, limit)

    def _tell(self, status):
        self.status = status
        self.status_changed.emit(status)

    def _fail(self, error):
        self.has_failed = True
        self._tell(i18nc("@info:status", "Could not load: %1", error))

    def _reset(self, items):
        self.beginResetModel()
        self.generation += 1
        self.items = items
        self.source = None
        self.status = ""
        self.has_failed = False
        self.next_request = None
        self.accept = None
        self.empty_pages = 0
        self.rejected = []
        self.best = None
        self.leading_ids = set()
        self.notice = ""
        self.loading = False
        self.movable = False
        self.failures = 0
        self.retry_timer.stop()
        self.endResetModel()

    def _append(self, items):
        if not items:
            return
        first = len(self.items)
        self.beginInsertRows(QModelIndex(), first, first + len(items) - 1)
        self.items.extend(items)
        self.endInsertRows()

    def _on_first(self, generation, items):
        if generation != self.generation:
            return
        self.loading = False
        self.leading_ids = {item["id"] for item in items}
        self._append(items)
        if items:
            self._tell("")
        else:
            self.fetchMore()

    def _on_reply(self, generation, params, reply):
        if generation != self.generation:
            return
        self.loading = False
        if "error" in reply:
            if self._uses_fallback(reply):
                return
            # The view asks for it again, but not at once.
            self.retry_timer.start(
                RETRY_MS * 2 ** min(self.failures, MAX_RETRIES - 1))
            self.failures += 1
            self._fail(reply["error"])
            return
        self.failures = 0
        self.next_request = None
        if params.get("meta") == "sorts":
            self.sorts_changed.emit(reply.get("sorts", []),
                                    reply.get("sort", ""))
        learn_discs(reply["items"])
        items = self._choose(reply["items"])
        self._append(items)
        self.next_request = following_request(reply, params)
        self.empty_pages = 0 if items else self.empty_pages + 1
        if not items:
            limit = MAX_EMPTY_PAGES if self.items else self.patience
            if self.next_request and self.empty_pages < limit:
                # The view only asks for more when it receives something.
                self.fetchMore()
                return
            if self.items:
                self.next_request = None
            else:
                self._show_rejected()
        self._tell(
            "" if self.items else i18nc("@info:status", "No results."))

    def _uses_fallback(self, reply):
        """Ask for the list in another way if Apple does not accept this."""
        path, _params, options = self.source
        params = options["fallback"]
        if params is None or reply.get("status") != BAD_REQUEST:
            return False
        self.source = path, params, {**options, "fallback": None}
        self.next_request = path, params
        self.sorts_changed.emit([], "")
        self.fetchMore()
        return True

    def _choose(self, items):
        """Return which of the results are shown."""
        items = [item for item in items if item["id"] not in self.leading_ids]
        if not self.accept:
            return items
        if self.best is None and items:
            self.best = items[0]
        accepted = []
        for item in items:
            (accepted if self.accept(item) else self.rejected).append(item)
        if (accepted and not self.items and self.best is not accepted[0]
                and self.accept.is_variant(self.best)):
            accepted.insert(0, self.best)
        if accepted or self.items:
            self.rejected = []
        return accepted

    def _show_rejected(self):
        """Show all the results, since none is what the user asks for."""
        if not self.rejected:
            return
        self.notice = i18nc(
            "@info", "Nothing has all the words of the search. This is what "
            "Apple Music finds.")
        self.accept = None
        self._append(self.rejected)
        self.rejected = []

    def _on_retry(self):
        if self.failures <= MAX_RETRIES:
            self.can_retry.emit()

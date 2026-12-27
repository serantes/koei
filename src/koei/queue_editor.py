"""Changes to the queue: moving and removing songs or whole albums."""

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QAction, QIcon, QKeySequence

from .i18n import i18n


def album_rows(items, row):
    """Return the rows of the album around one, without gaps."""
    album = items[row]["album"]
    first = last = row
    if album:
        while first > 0 and items[first - 1]["album"] == album:
            first -= 1
        while last + 1 < len(items) and items[last + 1]["album"] == album:
            last += 1
    return list(range(first, last + 1))


def moved(count, rows, target):
    """Return the order of a list after moving rows before the target one."""
    chosen = set(rows)
    return ([row for row in range(target) if row not in chosen]
            + sorted(chosen)
            + [row for row in range(target, count) if row not in chosen])


class QueueEditor(QObject):
    """Actions that change the queue, for the selected rows of its list."""

    def __init__(self, backend, view, parent=None):
        super().__init__(parent)
        self.backend = backend
        self.view = view
        self.active = False
        self.pending_rows = None
        self.actions = [
            self._action(i18n("Play next"), self._play_next, "go-next"),
            self._action(i18n("Move songs up"), lambda: self._move_songs(-1),
                         "go-up", "Alt+Up"),
            self._action(i18n("Move songs down"), lambda: self._move_songs(1),
                         "go-down", "Alt+Down"),
            self._action(i18n("Remove songs"), self._remove_songs,
                         "list-remove", "Del"),
            None,
            self._action(i18n("Select album"), self._select_album,
                         "edit-select-all", "Ctrl+Shift+A"),
            self._action(i18n("Move album up"), lambda: self._move_album(-1),
                         "go-up", "Alt+Shift+Up"),
            self._action(i18n("Move album down"), lambda: self._move_album(1),
                         "go-down", "Alt+Shift+Down"),
            self._action(i18n("Remove album"), self._remove_album,
                         "list-remove", "Shift+Del"),
        ]
        view.rows_dropped.connect(self._move)
        view.selectionModel().selectionChanged.connect(self._update_actions)
        view.model().modelReset.connect(self._update_actions)
        self._update_actions()

    def set_active(self, active):
        """Tell whether the list shows the queue."""
        self.active = active
        self.pending_rows = None
        self._update_actions()

    def fill_menu(self, menu):
        """Add the actions to a menu."""
        for action in self.actions:
            if action:
                menu.addAction(action)
            else:
                menu.addSeparator()

    def restore_selection(self):
        """Select the rows that were moved, once the list shows the change."""
        rows, self.pending_rows = self.pending_rows, None
        if rows:
            self.view.select_rows(rows)
            self.view.scrollTo(self.view.model().index(rows[0]))

    def _action(self, text, function, icon, shortcut=""):
        action = QAction(QIcon.fromTheme(icon), text, self)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
            # Only in the list, since the text fields use some of these keys.
            action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        action.triggered.connect(lambda _checked=False: function())
        self.view.addAction(action)
        return action

    def _update_actions(self):
        enabled = self.active and bool(self.view.selectedIndexes())
        for action in self.actions:
            if action:
                action.setEnabled(enabled)

    def _items(self):
        return self.view.model().items

    def _album(self):
        """Return the rows of the album of the current song of the list."""
        rows = self.view.selected_rows()
        current = self.view.currentIndex().row()
        return album_rows(
            self._items(), current if current in rows else rows[0])

    def _arrange(self, order, selected=None):
        items = self._items()
        if order == list(range(len(items))):
            return
        self.pending_rows = selected
        self.backend.command(
            "arrange", [item["id"] for item in items], order)

    def _move(self, rows, target):
        if not self.active or not rows:
            return
        order = moved(len(self._items()), rows, target)
        first = order.index(min(rows))
        self._arrange(order, list(range(first, first + len(rows))))

    def _move_songs(self, step):
        rows = self.view.selected_rows()
        if step < 0:
            self._move(rows, max(rows[0] - 1, 0))
        else:
            self._move(rows, min(rows[-1] + 2, len(self._items())))

    def _move_album(self, step):
        """Move an album to the other side of the one next to it."""
        rows = self._album()
        items = self._items()
        if step < 0 and rows[0] > 0:
            self._move(rows, album_rows(items, rows[0] - 1)[0])
        elif step > 0 and rows[-1] + 1 < len(items):
            self._move(rows, album_rows(items, rows[-1] + 1)[-1] + 1)

    def _play_next(self):
        position = self.parent().queue["position"]
        rows = [row for row in self.view.selected_rows() if row != position]
        self._move(rows, position + 1)

    def _select_album(self):
        self.view.select_rows(self._album())

    def _remove_songs(self):
        self._remove(self.view.selected_rows())

    def _remove_album(self):
        self._remove(self._album())

    def _remove(self, rows):
        removed = set(rows)
        self._arrange([row for row in range(len(self._items()))
                       if row not in removed])

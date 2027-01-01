"""Changes to the queue: adding, moving and removing songs or albums."""

from functools import partial

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction, QIcon, QKeySequence

from .additions import AT_END, FOLLOWING, NOW, REPLACE
from .constants import ARTIST_TYPES, LIBRARY_PREFIX
from .i18n import i18nc


def same_album(song, following):
    """Return whether a song and the one after it are of the same album.

    There are albums with the same name. The songs of an album of the catalog
    have the same artwork. Those of the library may have another one, but the
    next album has another artist and its numbers start again.
    """
    if not song["album"] or song["album"] != following["album"]:
        return False
    if song["artwork"] == following["artwork"]:
        return True
    if not any(item["id"].startswith(LIBRARY_PREFIX)
               for item in (song, following)):
        return False
    # The number is not always known.
    (disc, track), (next_disc, next_track) = (
        (item.get("disc") or 1, item.get("track") or 0)
        for item in (song, following))
    return (song["artist"] == following["artist"] or not next_track
            or (next_disc, next_track) > (disc, track))


def album_rows(items, row):
    """Return the rows of the album around one, without gaps."""
    first = last = row
    while first > 0 and same_album(items[first - 1], items[first]):
        first -= 1
    while last + 1 < len(items) and same_album(items[last], items[last + 1]):
        last += 1
    return list(range(first, last + 1))


def moved(count, rows, target):
    """Return the order of a list after moving rows before the target one."""
    chosen = set(rows)
    return ([row for row in range(target) if row not in chosen]
            + sorted(chosen)
            + [row for row in range(target, count) if row not in chosen])


def enqueue_options(items):
    """Return the ways of adding some items to the queue.

    Each one has its text, its icon, the place where the items go, and whether
    the newest albums of an artist go first.
    """
    icons = {
        NOW: "media-playback-start", REPLACE: "document-replace",
        AT_END: "media-playlist-append", FOLLOWING: "go-next"}
    if any(item["type"] in ARTIST_TYPES for item in items):
        options = [
            (i18nc("@action:inmenu", "Play now, oldest first"), NOW, False),
            (i18nc("@action:inmenu", "Play now, newest first"), NOW, True),
            (i18nc("@action:inmenu", "Replace queue, oldest first"),
             REPLACE, False),
            (i18nc("@action:inmenu", "Replace queue, newest first"),
             REPLACE, True),
            (i18nc("@action:inmenu", "Add to queue, oldest first"),
             AT_END, False),
            (i18nc("@action:inmenu", "Add to queue, newest first"),
             AT_END, True),
            (i18nc("@action:inmenu", "Play next, oldest first"),
             FOLLOWING, False),
            (i18nc("@action:inmenu", "Play next, newest first"),
             FOLLOWING, True)]
    else:
        options = [
            (i18nc("@action:inmenu", "Play now"), NOW, False),
            (i18nc("@action:inmenu", "Replace queue"), REPLACE, False),
            (i18nc("@action:inmenu", "Add to queue"), AT_END, False),
            (i18nc("@action:inmenu", "Play next"), FOLLOWING, False)]
    return [(text, icons[place], place, newest)
            for text, place, newest in options]


class QueueEditor(QObject):
    """Actions that change the queue, for the selected rows of its list.

    Signals:
        message: What has been done, if it may not be seen.
    """

    message = Signal(str)

    def __init__(self, backend, view, adder, parent=None):
        """Create the actions.

        Args:
            backend: Player whose queue is changed.
            view: List that shows the queue, or other items.
            adder: QueueAdder that adds the items of the other lists.
            parent: Window, which knows the queue.
        """
        super().__init__(parent)
        self.backend = backend
        self.view = view
        self.adder = adder
        self.active = False
        self.pending_rows = None
        self.actions = [
            self._action(
                i18nc("@action:inmenu", "Play now"),
                self._play_now,
                "media-playback-start",
            ),
            self._action(
                i18nc("@action:inmenu", "Play next"),
                self._play_next,
                "go-next",
            ),
            self._action(
                i18nc("@action:inmenu", "Move songs up"),
                lambda: self._move_songs(-1),
                "go-up",
                "Alt+Up",
            ),
            self._action(
                i18nc("@action:inmenu", "Move songs down"),
                lambda: self._move_songs(1),
                "go-down",
                "Alt+Down",
            ),
            self._action(
                i18nc("@action:inmenu", "Remove songs"),
                self._remove_songs,
                "list-remove",
                "Del",
            ),
            None,
            self._action(
                i18nc("@action:inmenu", "Select album"),
                self._select_album,
                "edit-select-all",
                "Ctrl+Shift+A",
            ),
            self._action(
                i18nc("@action:inmenu", "Move album up"),
                lambda: self._move_album(-1),
                "go-up",
                "Alt+Shift+Up",
            ),
            self._action(
                i18nc("@action:inmenu", "Move album down"),
                lambda: self._move_album(1),
                "go-down",
                "Alt+Shift+Down",
            ),
            self._action(
                i18nc("@action:inmenu", "Remove album"),
                self._remove_album,
                "list-remove",
                "Shift+Del",
            ),
        ]
        # Those of the artists are only visible if one is selected.
        self.add_actions = {
            is_artist: [
                self._action(text, partial(self._enqueue, *how), icon)
                for text, icon, *how in enqueue_options(
                    [{"type": ARTIST_TYPES[0]}] if is_artist else [])]
            for is_artist in (False, True)}
        # These ones also work while another list is open.
        self.undo_action = self._action(
            i18nc("@action:inmenu", "Undo"), self._undo, "edit-undo",
            QKeySequence.StandardKey.Undo, Qt.ShortcutContext.WindowShortcut)
        self.redo_action = self._action(
            i18nc("@action:inmenu", "Redo"), self._redo, "edit-redo",
            QKeySequence.StandardKey.Redo, Qt.ShortcutContext.WindowShortcut)
        self.clear_action = self._action(
            i18nc("@action:inmenu", "Clear queue"),
            self._clear,
            "edit-clear-all",
        )
        view.rows_dropped.connect(self._move)
        view.selectionModel().selectionChanged.connect(self._update_actions)
        view.model().modelReset.connect(self._update_actions)
        backend.state_changed.connect(lambda _state: self._update_undo())
        adder.changed.connect(self._update_undo)
        self._update_actions()
        self._update_undo()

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
        menu.addSeparator()
        menu.addActions(
            [self.undo_action, self.redo_action, self.clear_action])

    def fill_main_menu(self, menu):
        """Add also the actions for the items of the other lists."""
        for actions in self.add_actions.values():
            menu.addActions(actions)
        menu.addSeparator()
        self.fill_menu(menu)
        menu.aboutToShow.connect(self._update_actions)

    def selected_ids(self):
        """Return the songs that are selected, before the list changes."""
        items = self._items()
        return [items[row]["id"] for row in self.view.selected_rows()]

    def restore_selection(self, previous=()):
        """Select something after the list has changed.

        They are the rows that the user has moved, the songs that were
        selected before, or the song that is playing.

        Args:
            previous: Identifiers of the songs that were selected.
        """
        items = self._items()
        moved_rows, self.pending_rows = self.pending_rows, None
        rows = self._visible(
            [row for row in moved_rows or [] if row < len(items)])
        if rows:
            self.view.select_rows(rows)
            self.view.scrollTo(self.view.model().index(rows[0]))
            return
        first_rows = {}
        for row, item in enumerate(items):
            first_rows.setdefault(item["id"], row)
        rows = sorted(
            {first_rows[song] for song in previous if song in first_rows})
        position = max(self.parent().queue["position"], 0)
        if not rows and items:
            rows = self._visible([min(position, len(items) - 1)])
        self.view.select_rows(rows)

    def _visible(self, rows):
        """Return the rows that are not hidden, or the nearest one."""
        kept = [row for row in rows if not self.view.isRowHidden(row)]
        shown = self.view.visible_rows()
        if kept or not rows or not shown:
            return kept
        return [next((row for row in shown if row >= rows[0]), shown[-1])]

    def _action(self, text, function, icon, shortcut="",
                context=Qt.ShortcutContext.WidgetShortcut):
        action = QAction(QIcon.fromTheme(icon), text, self)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
            # Most of them only in the list, since the text fields use some of
            # these keys.
            action.setShortcutContext(context)
        action.triggered.connect(lambda _checked=False: function())
        self.view.addAction(action)
        return action

    def _update_actions(self):
        enabled = self.active and bool(self.view.selectedIndexes())
        for action in self.actions:
            if action:
                action.setEnabled(enabled)
        # The ones with the same name as those of the other lists.
        for action in self.actions[:2]:
            action.setVisible(self.active)
        items = [] if self.active else self._chosen_items()
        artist_selected = any(item["type"] in ARTIST_TYPES for item in items)
        for is_artist, actions in self.add_actions.items():
            for action in actions:
                action.setVisible(
                    not self.active and is_artist == artist_selected)
                action.setEnabled(bool(items))
        self.clear_action.setEnabled(bool(self.parent().queue["items"]))

    def _update_undo(self):
        state = self.backend.state
        self.undo_action.setEnabled(
            bool(state.get("canUndo")) or self.adder.is_waiting())
        self.redo_action.setEnabled(bool(state.get("canRedo")))

    def _chosen_items(self):
        """Return the selected items, or the one to which the list points."""
        items = self._items()
        rows = self.view.selected_rows()
        current = self.view.currentIndex()
        # The rows that separate the others are not items.
        if not rows and current.flags() & Qt.ItemFlag.ItemIsSelectable:
            rows = [current.row()]
        return [items[row] for row in rows]

    def _enqueue(self, place, newest):
        self.adder.add(self._chosen_items(), place, newest)

    def _undo(self):
        """Undo the last change, or what was going to be added."""
        if self.adder.cancel_last():
            return
        self.backend.command("undo")
        self.message.emit(
            i18nc("@info:status", "The last change of the queue was undone."))

    def _redo(self):
        self.backend.command("redo")
        self.message.emit(
            i18nc("@info:status", "The change of the queue was redone."))

    def _clear(self):
        items = self.parent().queue["items"]
        self.backend.command("arrange", [item["id"] for item in items], [])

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
        # Past the next song that is seen, and any hidden ones before it.
        shown = self.view.visible_rows()
        if step < 0:
            self._move(rows, max(
                (row for row in shown if row < rows[0]), default=rows[0]))
        else:
            self._move(rows, min(
                (row for row in shown if row > rows[-1]),
                default=rows[-1]) + 1)

    def _move_album(self, step):
        """Move an album to the other side of the one next to it."""
        rows = self._album()
        items = self._items()
        if step < 0 and rows[0] > 0:
            self._move(rows, album_rows(items, rows[0] - 1)[0])
        elif step > 0 and rows[-1] + 1 < len(items):
            self._move(rows, album_rows(items, rows[-1] + 1)[-1] + 1)

    def _play_now(self):
        """Play the selected songs, one after another."""
        rows = self.view.selected_rows()
        position = self.parent().queue["position"]
        if rows != list(range(rows[0], rows[-1] + 1)):
            # They are joined after the current song, or from it on.
            order = moved(
                len(self._items()),
                [row for row in rows if row != position], position + 1)
            rows = sorted(order.index(row) for row in rows)
            self._arrange(order, rows)
        self.backend.command("jump", rows[0])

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
        order = [row for row in range(len(self._items()))
                 if row not in removed]
        # The song that takes the place of the first one is selected.
        self._arrange(order, [min(rows[0], max(len(order) - 1, 0))])

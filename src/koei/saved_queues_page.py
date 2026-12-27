"""Section of the saved queues: their tree, its actions and its dialogs."""

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, Qt, Signal
from PySide6.QtGui import QAction, QDrag, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QToolBar,
    QToolButton,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from .i18n import i18nc, i18ncp
from .saved_queues import SavedQueuesModel

AUTO_EXPAND_MS = 700


def top_level_name():
    """Return how the place outside every folder is called."""
    return i18nc("@item:inlistbox place of a saved queue", "No folder")


def ask_name(parent, title, name=""):
    """Ask for a name and return it, or "" if the user cancels."""
    name, accepted = QInputDialog.getText(
        parent, title, i18nc("@label:textbox", "Name:"), text=name)
    return name.strip() if accepted else ""


def ask_new_folder(parent, model, folder):
    """Create a folder inside another one, or return None."""
    name = ask_name(parent, i18nc("@title:window", "New Folder"))
    return model.add_folder(folder, name) if name else None


class SaveQueueDialog(QDialog):
    """Asks for the name and the folder of the queue to save."""

    def __init__(self, model, folder, parent=None):
        super().__init__(parent)
        self.model = model
        self.setWindowTitle(i18nc("@title:window", "Save Queue"))
        self.name = QLineEdit()
        self.folder = QComboBox()
        new_folder = QPushButton(
            QIcon.fromTheme("folder-new"),
            i18nc("@action:button", "New folder…"))
        new_folder.setAutoDefault(False)
        new_folder.clicked.connect(self._add_folder)
        folder_layout = QHBoxLayout()
        folder_layout.addWidget(self.folder, 1)
        folder_layout.addWidget(new_folder)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.save_button = buttons.button(QDialogButtonBox.StandardButton.Save)
        self.save_button.setEnabled(False)
        self.name.textChanged.connect(
            lambda text: self.save_button.setEnabled(bool(text.strip())))
        layout = QFormLayout(self)
        layout.addRow(i18nc("@label:textbox", "Name:"), self.name)
        layout.addRow(i18nc("@label:listbox", "Folder:"), folder_layout)
        layout.addRow(buttons)
        self._list_folders(folder)

    def chosen(self):
        """Return the folder and the name."""
        return (self.folders[self.folder.currentIndex()],
                self.name.text().strip())

    def accept(self):
        """Close the dialog, unless another queue must not be replaced."""
        folder, name = self.chosen()
        if not name:
            return
        if self.model.find(folder, name, False).isValid():
            answer = QMessageBox.question(
                self, self.windowTitle(),
                i18nc("@info",
                      "“%1” already exists. Do you want to replace it?",
                      name))
            if answer != QMessageBox.StandardButton.Yes:
                return
        super().accept()

    def _list_folders(self, chosen):
        folders = self.model.folders()
        self.folders = [QModelIndex(), *(index for _, index in folders)]
        self.folder.clear()
        self.folder.addItems(
            [top_level_name(), *(path for path, _ in folders)])
        self.folder.setCurrentIndex(self.folders.index(chosen))

    def _add_folder(self):
        folder = ask_new_folder(self, self.model, self.chosen()[0])
        if folder:
            self._list_folders(folder)


class SavedQueuesTree(QTreeView):
    """Tree whose rows can be dragged to another folder.

    Signals:
        dropped: Index that was dragged and folder where it was dropped.
    """

    dropped = Signal(QModelIndex, QModelIndex)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.find = None
        # Folders that were collapsed before the filter opened them.
        self.opened_folders = []
        self.setHeaderHidden(True)
        self.setUniformRowHeights(True)
        self.setExpandsOnDoubleClick(False)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setAutoExpandDelay(AUTO_EXPAND_MS)

    def expanded_items(self, index):
        """Return the items that are expanded, from an index down."""
        items = []
        if self.isExpanded(index):
            items.append(self.model().itemFromIndex(index))
        for child in self.model().children(index):
            items += self.expanded_items(child)
        return items

    def set_filter(self, find):
        """Show only what has a name that is accepted, and its folders.

        If the name is that of a folder, everything that it has is shown.

        Args:
            find: Function that receives a name, or None to show everything.
        """
        self.find = find
        self.apply_filter()
        if not find:
            for folder in self.opened_folders:
                if folder.isValid():
                    self.collapse(QModelIndex(folder))
            self.opened_folders.clear()

    def apply_filter(self):
        """Filter the tree again, after it has changed."""
        self._filter_folder(QModelIndex(), self.find is None)
        if self.is_hidden(self.currentIndex()):
            # Otherwise the actions would change what is not seen.
            self.setCurrentIndex(QModelIndex())

    def is_hidden(self, index):
        """Return whether the filter hides an index."""
        return index.isValid() and self.isRowHidden(
            index.row(), index.parent())

    def is_empty(self):
        """Return whether nothing is shown."""
        return all(map(self.is_hidden, self.model().children(QModelIndex())))

    def _filter_folder(self, folder, show_all):
        """Filter what a folder has, and return whether something is shown."""
        any_shown = False
        for index in self.model().children(folder):
            shown = show_all or self.find(index.data())
            if self.model().is_folder(index):
                has_shown = self._filter_folder(index, shown)
                if has_shown and not shown and not self.isExpanded(index):
                    self.opened_folders.append(QPersistentModelIndex(index))
                    self.expand(index)
                shown = shown or has_shown
            self.setRowHidden(index.row(), folder, not shown)
            any_shown = any_shown or shown
        return any_shown

    def startDrag(self, _actions):
        """Drag the current row, which only dropEvent() moves.

        The view would remove the selected row at the end if the system says
        that it was moved, whatever the event says, and by then that is the
        row in its new place.
        """
        index = self.currentIndex()
        if not index.isValid():
            return
        drag = QDrag(self)
        drag.setMimeData(self.model().mimeData([index]))
        drag.setPixmap(self.viewport().grab(
            self.visualRect(index) & self.viewport().rect()))
        drag.exec(Qt.DropAction.MoveAction)

    def dropEvent(self, event):
        """Report the move instead of letting the view change the model."""
        if event.source() is not self:
            event.ignore()
            return
        folder = self.indexAt(event.position().toPoint())
        if (self.dropIndicatorPosition()
                != QAbstractItemView.DropIndicatorPosition.OnItem):
            # Between two rows, or below all of them.
            folder = folder.parent()
        event.accept()
        self.stopAutoScroll()
        self.setState(QAbstractItemView.State.NoState)
        self.viewport().update()
        self.dropped.emit(self.currentIndex(), folder)


class SavedQueuesPage(QWidget):
    """Tree of the saved queues with the buttons to manage them.

    Signals:
        opened: Name and songs of the queue whose songs have to be shown.
        replace_requested: Songs that have to replace those of the queue.
        add_requested: Songs to add to the queue.
        message: Text for the user.
        hidden_selected: What has to be selected is hidden by the filter.
    """

    opened = Signal(str, list)
    replace_requested = Signal(list)
    add_requested = Signal(list)
    message = Signal(str)
    hidden_selected = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.queue = []
        self.model = SavedQueuesModel(self)
        self.model.save_failed.connect(
            lambda error: self.message.emit(i18nc(
                "@info:status", "The queues could not be saved: %1", error)))
        self.tree = SavedQueuesTree()
        self.tree.setModel(self.model)
        self.tree.expandAll()
        self.tree.activated.connect(self._activate)
        self.tree.dropped.connect(self._move)
        self.tree.customContextMenuRequested.connect(self._show_menu)

        self.save_action = self._action(
            i18nc("@action", "Save queue…"), self.save_queue,
            "document-save", "Ctrl+S")
        # It is also in the menu of the window, for the other sections.
        self.save_action.setShortcutContext(
            Qt.ShortcutContext.WindowShortcut)
        self.replace_action = self._action(
            i18nc("@action", "Replace queue"),
            lambda: self.replace_requested.emit(self._songs()),
            "media-playback-start")
        self.replace_action.setToolTip(i18nc(
            "@info:tooltip", "Play this queue instead of the current one"))
        self.add_action = self._action(
            i18nc("@action", "Add to queue"),
            lambda: self.add_requested.emit(self._songs()),
            "media-playlist-append")
        self.folder_action = self._action(
            i18nc("@action", "New folder…"), self._add_folder, "folder-new")
        self.rename_action = self._action(
            i18nc("@action", "Rename…"), self._rename, "edit-rename", "F2")
        self.move_menu = QMenu(i18nc("@title:menu", "Move to folder"), self)
        self.move_menu.setIcon(QIcon.fromTheme("folder-move"))
        self.move_menu.aboutToShow.connect(self._fill_move_menu)
        self.move_action = self.move_menu.menuAction()
        self.delete_action = self._action(
            i18nc("@action", "Delete"), self._delete, "edit-delete", "Del")

        self.toolbar = QToolBar()
        self.toolbar.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.toolbar.addActions([self.replace_action, self.add_action])
        self.toolbar.addSeparator()
        self.toolbar.addActions([
            self.save_action, self.folder_action, self.rename_action,
            self.move_action, self.delete_action])
        self.toolbar.widgetForAction(self.move_action).setPopupMode(
            QToolButton.ToolButtonPopupMode.InstantPopup)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.tree, 1)

        self.tree.selectionModel().selectionChanged.connect(
            self._update_actions)
        self.model.changed.connect(self.tree.apply_filter)
        self.model.changed.connect(self._update_actions)
        self.set_queue([])
        self._update_actions()

    def set_queue(self, songs):
        """Set the songs of the player, which are those that are saved."""
        self.queue = songs
        self.save_action.setEnabled(bool(songs))

    def save_queue(self):
        """Ask where to save the queue of the player, and save it."""
        # The queue can change while the dialog is open.
        songs = self.queue
        dialog = SaveQueueDialog(
            self.model, self._selected_folder(), self.window())
        if dialog.exec() == QDialog.DialogCode.Accepted:
            folder, name = dialog.chosen()
            # Before saving, so it does not hide an error.
            self.message.emit(i18nc("@info:status", "Queue saved: %1", name))
            self._select(self.model.save_queue(folder, name, songs))
        dialog.deleteLater()

    def _action(self, text, function, icon, shortcut=""):
        action = QAction(QIcon.fromTheme(icon), text, self)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
            action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        action.triggered.connect(lambda _checked=False: function())
        self.tree.addAction(action)
        return action

    def _selected(self):
        """Return the selected index, which is not valid if there is none."""
        return next(iter(self.tree.selectedIndexes()), QModelIndex())

    def _selected_folder(self):
        """Return the selected folder, or that of the selected queue."""
        index = self._selected()
        return index if self.model.is_folder(index) else index.parent()

    def _songs(self):
        return self.model.songs(self._selected())

    def _select(self, index):
        if self.tree.is_hidden(index):
            self.hidden_selected.emit()
        self.tree.setCurrentIndex(index)
        self.tree.scrollTo(index)

    def _update_actions(self):
        index = self._selected()
        is_queue = not self.model.is_folder(index)
        self.replace_action.setEnabled(is_queue)
        self.add_action.setEnabled(is_queue)
        for action in (self.rename_action, self.delete_action):
            action.setEnabled(index.isValid())
        self.move_action.setEnabled(
            index.isValid() and bool(self._destinations(index)))

    def _activate(self, index):
        if self.model.is_folder(index):
            self.tree.setExpanded(index, not self.tree.isExpanded(index))
        else:
            self.opened.emit(index.data(), self.model.songs(index))

    def _show_menu(self, point):
        index = self.tree.indexAt(point)
        if not index.isValid():
            self.tree.clearSelection()
        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        if index.isValid():
            if not self.model.is_folder(index):
                menu.addActions([self.replace_action, self.add_action])
                menu.addSeparator()
            menu.addActions([
                self.rename_action, self.move_action, self.delete_action])
            menu.addSeparator()
        menu.addActions([self.folder_action, self.save_action])
        menu.popup(self.tree.viewport().mapToGlobal(point))

    def _destinations(self, index):
        """Return the name and index of the folders where it can go."""
        places = [(top_level_name(), QModelIndex()), *self.model.folders()]
        return [(name, folder) for name, folder in places
                if self.model.can_move(index, folder)]

    def _fill_move_menu(self):
        self.move_menu.clear()
        index = self._selected()
        for name, folder in self._destinations(index):
            # A single "&" would mark a shortcut.
            action = self.move_menu.addAction(name.replace("&", "&&"))
            action.triggered.connect(
                lambda _checked=False, folder=folder:
                self._move(index, folder))

    def _add_folder(self):
        folder = ask_new_folder(
            self.window(), self.model, self._selected_folder())
        if folder:
            self._select(folder)

    def _rename(self):
        index = self._selected()
        name = ask_name(
            self.window(), i18nc("@title:window", "Rename"), index.data())
        if name:
            self._change(index, name, lambda: self.model.rename(index, name))

    def _move(self, index, folder):
        if index.isValid() and self.model.can_move(index, folder):
            self._change(
                index, index.data(), lambda: self.model.move(index, folder))

    def _change(self, index, name, change):
        """Change the place of a row, keeping its folders expanded."""
        expanded = self.tree.expanded_items(index)
        moved = change()
        if moved is None:
            self.message.emit(i18nc(
                "@info:status", "There is already another “%1” there.", name))
            return
        for item in expanded:
            self.tree.expand(self.model.indexFromItem(item))
        self._select(moved)

    def _delete(self):
        index = self._selected()
        count = len(self.model.queues(index))
        if self.model.is_folder(index) and count:
            text = i18ncp(
                "@info %2 is the name of a folder",
                "Delete the folder “%2” and the %1 queue that it has?",
                "Delete the folder “%2” and the %1 queues that it has?",
                count, index.data())
        else:
            text = i18nc("@info", "Delete “%1”?", index.data())
        answer = QMessageBox.question(
            self.window(), i18nc("@title:window", "Delete"), text)
        if answer == QMessageBox.StandardButton.Yes:
            self.model.remove(index)

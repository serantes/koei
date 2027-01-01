"""Dialog to choose the playlist to which some songs are added."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from .i18n import i18nc
from .saved_queues_page import ask_name
from .utils import remove_accents

SIZE = (420, 460)


def _simplify(text):
    return remove_accents(text).casefold()


class PlaylistDialog(QDialog):
    """Shows the playlists that the user can change, and lets them add one.

    Attributes:
        playlist: The one that has been chosen, or None. If it is new, its
            "id" is "".
    """

    def __init__(self, account, parent=None):
        super().__init__(parent)
        self.account = account
        self.playlist = None
        # Those that can be chosen, or None until they arrive.
        self.playlists = None
        self.setWindowTitle(i18nc("@title:window", "Add to Playlist"))
        self.resize(*SIZE)
        self.field = QLineEdit()
        self.field.setPlaceholderText(i18nc("@info:placeholder", "Filter…"))
        self.field.setClearButtonEnabled(True)
        self.field.textChanged.connect(self._show)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _item: self.accept())
        self.list.currentRowChanged.connect(self._update_buttons)
        self.message = QLabel()
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setWordWrap(True)
        self.retry_button = QPushButton(i18nc("@action:button", "Retry"))
        self.retry_button.setAutoDefault(False)
        self.retry_button.clicked.connect(self._load)
        new_button = QPushButton(
            QIcon.fromTheme("list-add"),
            i18nc("@action:button", "New playlist…"))
        new_button.setAutoDefault(False)
        new_button.clicked.connect(self._create)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel)
        buttons.addButton(new_button, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.ok_button.setText(i18nc("@action:button", "Add"))
        status = QHBoxLayout()
        status.addWidget(self.message, 1)
        status.addWidget(self.retry_button)
        layout = QVBoxLayout(self)
        layout.addWidget(self.field)
        layout.addLayout(status)
        layout.addWidget(self.list, 1)
        layout.addWidget(buttons)
        account.playlists_found.connect(self._on_playlists)
        self._load()

    def accept(self):
        """Close the dialog if a playlist is selected."""
        item = self.list.currentItem()
        if item:
            self.playlist = item.data(Qt.ItemDataRole.UserRole)
            super().accept()

    def _load(self):
        self._tell(i18nc("@info:status", "Loading…"))
        self.account.find_playlists()

    def _tell(self, text, can_retry=False):
        self.message.setText(text)
        self.message.setVisible(bool(text))
        self.retry_button.setVisible(can_retry)
        self._update_buttons()

    def _update_buttons(self, _row=-1):
        self.ok_button.setEnabled(self.list.currentItem() is not None)

    def _on_playlists(self, playlists, error):
        if error:
            self._tell(
                i18nc("@info:status", "Could not load: %1", error), True)
            return
        self.playlists = playlists
        self._show()

    def _show(self):
        """Show the playlists whose name has the text of the field."""
        if self.playlists is None:
            return
        text = _simplify(self.field.text())
        current = self.list.currentItem()
        chosen = (current.data(Qt.ItemDataRole.UserRole)["id"] if current
                  else self.account.last_playlist_id)
        self.list.clear()
        for playlist in self.playlists:
            if text in _simplify(playlist["title"]):
                item = QListWidgetItem(playlist["title"])
                item.setData(Qt.ItemDataRole.UserRole, playlist)
                self.list.addItem(item)
                if playlist["id"] == chosen:
                    self.list.setCurrentItem(item)
        if not self.list.currentItem():
            self.list.setCurrentRow(0)
        if not self.playlists:
            self._tell(i18nc(
                "@info", "You do not have any playlist that can be changed."))
        elif not self.list.count():
            self._tell(i18nc("@info", "Nothing matches the filter."))
        else:
            self._tell("")

    def _create(self):
        name = ask_name(self, i18nc("@title:window", "New Playlist"))
        if name:
            self.playlist = {"id": "", "title": name}
            super().accept()

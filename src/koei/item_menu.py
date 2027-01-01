"""Menus with what can be done with songs, albums, artists and playlists."""

from functools import partial

from PySide6.QtGui import QAction, QIcon

from .constants import ALBUM_TYPES, PLAYING_SONG_TYPE, SONG_TYPES
from .i18n import i18nc
from .queue_editor import enqueue_options
from .widgets import star_icon


def favorite_text(favorite):
    """Return the text of adding an item to the favorites, or removing it."""
    return (i18nc("@action:inmenu", "Add to favorites") if favorite
            else i18nc("@action:inmenu", "Remove from favorites"))


def library_text():
    """Return the text of adding some items to the library."""
    return i18nc("@action:inmenu", "Add to library")


class StatusAction(QAction):
    """Action of an item that depends on what it is for the user.

    It follows the account, because Apple may answer when the menu is already
    open.
    """

    def __init__(self, account, item, parent):
        super().__init__(parent)
        self.account = account
        self.item = item
        self.show_status()
        account.changed.connect(self.show_status)
        account.find(item)


class FavoriteAction(StatusAction):
    """Adds an item to the favorites, or removes it if it is one."""

    def __init__(self, account, item, parent):
        super().__init__(account, item, parent)
        self.triggered.connect(lambda _checked=False: account.set_favorite(
            [item], not account.status(item).favorite))

    def show_status(self):
        """Show what the action would do, once it is known."""
        favorite = self.account.status(self.item).favorite
        self.setEnabled(favorite is not None)
        self.setText(favorite_text(not favorite))
        self.setIcon(star_icon(not favorite))


class LibraryAction(StatusAction):
    """Adds an item to the library, unless it is there."""

    def __init__(self, account, item, parent):
        super().__init__(account, item, parent)
        self.setIcon(QIcon.fromTheme("list-add"))
        self.triggered.connect(
            lambda _checked=False: account.add_to_library([item]))

    def show_status(self):
        """Show whether the item can be added, once it is known."""
        in_library = self.account.status(self.item).in_library
        self.setEnabled(in_library is False)
        self.setText(
            i18nc("@action:inmenu", "Already in your library") if in_library
            else library_text())


class ItemMenu:
    """Fills the menus of the lists, of the current song and of the bar."""

    def __init__(self, window, account):
        self.window = window
        self.account = account

    def fill_additions(self, menu, items):
        """Add the ways of putting some items in the queue."""
        for text, icon, place, newest in enqueue_options(items):
            menu.addAction(
                QIcon.fromTheme(icon), text,
                partial(self.window.adder.add, items, place, newest))
        menu.addSeparator()

    def fill(self, menu, items):
        """Add what can be done with some items outside the queue."""
        if len(items) == 1:
            self._fill_related(menu, items[0])
        if self.account.is_signed_in:
            self._fill_account(menu, items)

    def _fill_related(self, menu, item):
        """Add where a song or an album can lead to."""
        is_album = item["type"] in ALBUM_TYPES
        if not is_album and item["type"] not in (
                PLAYING_SONG_TYPE, *SONG_TYPES):
            return
        if not is_album:
            menu.addAction(
                QIcon.fromTheme("view-media-album-cover"),
                i18nc("@action:inmenu", "Go to album"),
                partial(self.window.go_to, item, "albums"))
        menu.addAction(
            QIcon.fromTheme("view-media-artist"),
            i18nc("@action:inmenu", "Go to artist"),
            partial(self.window.go_to, item, "artists"))
        menu.addSeparator()

    def _fill_account(self, menu, items):
        """Add how to keep some items in the account of the user."""
        account = self.account
        items = [item for item in items if account.can_be_favorite(item)]
        if not items:
            return
        new_items = [item for item in items if account.can_be_added(item)]
        if len(items) == 1:
            menu.addAction(FavoriteAction(account, items[0], menu))
            if new_items:
                menu.addAction(LibraryAction(account, items[0], menu))
        else:
            for favorite in (True, False):
                menu.addAction(
                    star_icon(favorite), favorite_text(favorite),
                    partial(account.set_favorite, items, favorite))
            if new_items:
                menu.addAction(
                    QIcon.fromTheme("list-add"), library_text(),
                    partial(account.add_to_library, new_items))
        menu.addAction(
            QIcon.fromTheme("view-media-playlist"),
            i18nc("@action:inmenu", "Add to playlist…"),
            partial(self.window.add_to_playlist, items))
        menu.addSeparator()

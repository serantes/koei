"""Favorites, library and playlists that the user has in Apple Music."""

import time
from collections import deque
from dataclasses import dataclass, replace
from functools import partial
from itertools import batched

from PySide6.QtCore import QObject, Signal

from .additions import cut_text
from .constants import PLAYING_SONG_TYPE
from .fetch import PAGE_LIMIT, collect_songs, fetch_all
from .i18n import i18nc, i18ncp
from .places import catalog_id, is_in_library
from .utils import remove_accents

CATALOG_PATH = "/v1/catalog/{storefront}"
LIBRARY_PATH = "/v1/me/library"
FAVORITES_PATH = "/v1/me/favorites"
PLAYLISTS_PATH = f"{LIBRARY_PATH}/playlists"

# What can be a favorite, and what can be added to the library.
FAVORITE_KINDS = ("songs", "albums", "artists", "playlists")
LIBRARY_KINDS = ("songs", "albums", "playlists")
# Items that are changed in each request.
GROUP_SIZE = 100
# Apple accepts the changes before making them, so for this time it may still
# tell what there was.
SETTLE_SECONDS = 30
MESSAGE_MS = 5000


@dataclass(frozen=True)
class Status:
    """What an item is for the user, or None if it is not known."""

    favorite: bool | None = None
    in_library: bool | None = None


def item_kind(item):
    """Return the type that an item has in the catalog."""
    if item["type"] == PLAYING_SONG_TYPE:
        return "songs"
    return item["type"].removeprefix("library-")


def resource(item):
    """Return the type and the identifier with which Apple knows an item."""
    kind = item_kind(item)
    return f"library-{kind}" if is_in_library(item) else kind, item["id"]


def _key(item):
    """Return what an item of the library and its original have in common."""
    return item_kind(item), catalog_id(item) or item["id"]


def _without_copies(items):
    """Return some items, each of them only once."""
    return [*{_key(item): item for item in items}.values()]


def _name_key(playlist):
    return remove_accents(playlist["title"]).casefold()


class Account(QObject):
    """Knows what the user has in Apple Music, and changes it.

    The changes are shown at once. If Apple does not accept one, it is told,
    and what there is becomes unknown.

    Attributes:
        is_signed_in: Whether there is an account.

    Signals:
        changed: Something is known about some items, or no longer known.
        playlists_found: Playlists that the user can change, by name, and an
            error or "".
        message: Something for the user, and the milliseconds that it is
            shown, or 0 if something else will be told later.
    """

    changed = Signal()
    playlists_found = Signal(list, str)
    message = Signal(str, int)

    def __init__(self, backend, parent=None):
        super().__init__(parent)
        self.backend = backend
        self.is_signed_in = False
        self.known = {}
        # Requests of the status of the items, and when they were changed.
        self.asked = {}
        self.change_times = {}
        # Changes that wait for the answer to the one that is being made.
        self.writes = deque()
        self.is_writing = False
        # Playlist that the user chose the last time.
        self.last_playlist_id = ""
        backend.state_changed.connect(self._on_state)

    def status(self, item):
        """Return the Status of an item."""
        return self.known.get(_key(item), Status())

    def find(self, item):
        """Ask for the status of an item, which may be another one now."""
        key = _key(item)
        changed = self.change_times.get(key)
        is_settling = (changed is not None
                       and time.monotonic() - changed < SETTLE_SECONDS)
        if (not self.is_signed_in or not self.can_be_favorite(item)
                or key in self.asked or is_settling):
            return
        request = self.asked[key] = object()
        kind, item_id = resource(item)
        in_library = is_in_library(item)
        fields = ["personalRating"] if in_library else [
            "inLibrary", "personalRating"]

        def on_reply(reply):
            if self.asked.get(key) is not request:
                return  # It has been changed, or the account is another one.
            del self.asked[key]
            for found in reply.get("items", [])[:1]:
                self.known[key] = Status(
                    found["favorite"], in_library or found["inLibrary"])
                self.changed.emit()

        self.backend.request(
            LIBRARY_PATH if in_library else CATALOG_PATH,
            {f"ids[{kind}]": item_id, f"fields[{kind}]": ",".join(fields),
             "relate": "library", "omit[resource]": "autos"}, on_reply)

    def can_be_favorite(self, item):
        """Return whether an item can be added to the favorites."""
        return item_kind(item) in FAVORITE_KINDS

    def can_be_added(self, item):
        """Return whether an item can be added to the library."""
        return item_kind(item) in LIBRARY_KINDS and not is_in_library(item)

    def set_favorite(self, items, favorite):
        """Add some items to the favorites, or remove them."""
        items = _without_copies(items)
        title, count = items[0]["title"], len(items)
        if favorite:
            done = (
                i18nc("@info:status", "Added to your favorites: %1", title)
                if count == 1 else i18ncp(
                    "@info:status", "%1 item added to your favorites",
                    "%1 items added to your favorites", count))
        else:
            done = (
                i18nc("@info:status", "Removed from your favorites: %1", title)
                if count == 1 else i18ncp(
                    "@info:status", "%1 item removed from your favorites",
                    "%1 items removed from your favorites", count))
        self._change("POST" if favorite else "DELETE", FAVORITES_PATH, items,
                     {"favorite": favorite}, done)

    def add_to_library(self, items):
        """Add some items of the catalog to the library."""
        items = _without_copies(items)
        done = (
            i18nc("@info:status", "Added to your library: %1",
                  items[0]["title"])
            if len(items) == 1 else i18ncp(
                "@info:status", "%1 item added to your library",
                "%1 items added to your library", len(items)))
        self._change("POST", LIBRARY_PATH, items, {"in_library": True}, done)

    def find_playlists(self):
        """Ask for the playlists that the user can change."""
        def on_reply(items, error, _rest):
            self.playlists_found.emit(
                [] if error else sorted(
                    (item for item in items if item["canEdit"]),
                    key=_name_key), error)

        fetch_all(
            self.backend, PLAYLISTS_PATH, {"limit": PAGE_LIMIT}, on_reply)

    def add_to_playlist(self, items, playlist):
        """Add the songs of some items at the end of a playlist.

        Args:
            items: Songs, albums, artists and playlists, in order.
            playlist: Where they are added. It is created with its "title" if
                its "id" is "".
        """
        title = playlist["title"]
        self.message.emit(
            i18nc("@info:status", "Adding songs to “%1”…", title), 0)

        def on_songs(songs, errors, is_cut):
            if errors:
                # It would be hard to know which ones are missing.
                self._tell_failure(title, errors[0])
            elif not songs:
                self.message.emit(
                    i18nc("@info:status", "There are no songs to add."),
                    MESSAGE_MS)
            else:
                self._add_songs(playlist, songs, is_cut)

        # The song that is playing has a type of its own.
        collect_songs(
            self.backend, [{**item, "type": resource(item)[0]}
                           for item in items], on_songs)

    def _add_songs(self, playlist, songs, is_cut, added=0):
        """Add some songs to a playlist, and the others when it answers.

        Args:
            playlist: Where they are added.
            songs: All the songs.
            is_cut: Whether some artist has more songs than those.
            added: How many of them are already in the playlist.
        """
        title = playlist["title"]
        group = songs[added:added + GROUP_SIZE]
        content = {"data": [
            {"id": item_id, "type": kind}
            for kind, item_id in map(resource, group)]}
        path = f"{PLAYLISTS_PATH}/{playlist['id']}/tracks"
        if not playlist["id"]:
            path = PLAYLISTS_PATH
            content = {"attributes": {"name": title},
                       "relationships": {"tracks": content}}

        def on_reply(reply):
            count = added + len(group)
            error = reply.get("error", "")
            created = playlist["id"] or next(
                (item["id"] for item in reply.get("items", [])), "")
            if not error and count == len(songs):
                self.last_playlist_id = created
                text = i18ncp(
                    "@info:status", "%1 song added to “%2”",
                    "%1 songs added to “%2”", count, title)
                self.message.emit(
                    cut_text(text) if is_cut else text, MESSAGE_MS)
            elif not error and created:
                self._add_songs(
                    {**playlist, "id": created}, songs, is_cut, count)
            else:
                self._tell_failure(
                    title, error or "?", added if error else count)

        # Other songs that the user adds to the playlist go after all these.
        self._write("POST", path, {}, content, on_reply, is_next=added > 0)

    def _tell_failure(self, title, error, added=0):
        """Tell why some songs are not in a playlist."""
        if added:
            text = i18ncp(
                "@info:status", "Only the first song has been added to “%2”: "
                "%3", "Only the first %1 songs have been added to “%2”: %3",
                added, title, error)
        else:
            text = i18nc(
                "@info:status", "Nothing has been added to “%1”: %2", title,
                error)
        self.message.emit(text, MESSAGE_MS)

    def _change(self, method, path, items, status, done):
        """Change some items, and tell it when Apple has accepted it.

        Args:
            method: HTTP method.
            path: Path of the request, which has the items as parameters.
            items: What to change.
            status: Attributes of their Status that are changed.
            done: Text for the user.
        """
        for key in map(_key, items):
            self.asked.pop(key, None)
            self.change_times[key] = time.monotonic()
            self.known[key] = replace(self.known.get(key, Status()), **status)
        self.changed.emit()
        groups = [*batched(items, GROUP_SIZE)]
        errors = []

        def on_reply(group, reply):
            if "error" in reply:
                errors.append(reply["error"])
                self._forget(group)
            if group is groups[-1]:
                self.message.emit(i18nc(
                    "@info:status", "Apple Music has not made the change: %1",
                    errors[0]) if errors else done, MESSAGE_MS)

        for group in groups:
            ids = {}
            for kind, item_id in map(resource, group):
                ids.setdefault(f"ids[{kind}]", []).append(item_id)
            self._write(
                method, path, {name: ",".join(those)
                               for name, those in ids.items()},
                None, partial(on_reply, group))

    def _forget(self, items):
        """Forget what is known about some items."""
        for key in map(_key, items):
            self.known.pop(key, None)
            self.change_times.pop(key, None)
        self.changed.emit()
        if len(items) == 1:
            self.find(items[0])

    def _write(self, *change, is_next=False):
        """Make a change when the previous ones have been answered.

        Args:
            change: Arguments of Backend.write().
            is_next: Whether it goes before the others that are waiting.
        """
        if is_next:
            self.writes.appendleft(change)
        else:
            self.writes.append(change)
        self._write_next()

    def _write_next(self):
        if self.is_writing or not self.writes:
            return
        self.is_writing = True
        *change, callback = self.writes.popleft()

        def on_reply(reply):
            self.is_writing = False
            callback(reply)
            self._write_next()

        self.backend.write(*change, on_reply)

    def _on_state(self, state):
        if state["authorized"] != self.is_signed_in:
            self.is_signed_in = state["authorized"]
            self.known.clear()
            self.asked.clear()
            self.change_times.clear()
            self.changed.emit()

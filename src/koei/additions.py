"""Songs that the user adds to the queue."""

from dataclasses import dataclass

from PySide6.QtCore import QObject, Signal

from .constants import SONG_TYPES
from .fetch import MAX_ALBUMS, collect_songs
from .i18n import i18nc, i18ncp

# Where the songs go: instead of the queue, at its end, after the current
# song, or there too, but playing them at once.
REPLACE, AT_END, FOLLOWING, NOW = "replace", "end", "following", "now"

# Places whose songs would not be in the order of the user if they did not
# wait for those that were added before to each place.
_FOLLOWERS = {
    REPLACE: {REPLACE, AT_END, FOLLOWING, NOW}, AT_END: {AT_END},
    FOLLOWING: {FOLLOWING}, NOW: {FOLLOWING, NOW}}
MESSAGE_MS = 5000


def cut_text(text):
    """Return a message with the limit of the albums of each artist."""
    return i18nc(
        "@info:status %1 is a message, such as “20 songs added to the queue”",
        "%1, only from the %2 most popular albums of each artist", text,
        MAX_ALBUMS)


@dataclass(eq=False)
class Addition:
    """Songs that the user wants in the queue, which are None at first."""

    place: str
    songs: list | None = None
    message: str = ""


class Additions:
    """Keeps the order in which the user adds songs to the queue.

    Apple Music takes a while to give the songs of an album, and more to give
    those of an artist, so what is asked for later can be ready before.
    """

    def __init__(self):
        self.waiting = []

    def start(self, place):
        """Return a new addition, which goes after the previous ones."""
        addition = Addition(place)
        self.waiting.append(addition)
        return addition

    def finish(self, addition, songs, message):
        """Give its songs to an addition.

        Returns:
            The additions that can be made now, in order.
        """
        if addition not in self.waiting:
            # The queue that it was for has been replaced, or the user does
            # not want it any longer.
            return []
        addition.songs, addition.message = songs, message
        if songs and addition.place == REPLACE:
            # The songs of the previous ones would not be in the new queue.
            del self.waiting[:self.waiting.index(addition)]
        ready, blocked = [], set()
        for other in self.waiting:
            if other.songs is None or (
                    other.songs and other.place in blocked):
                blocked |= _FOLLOWERS[other.place]
            else:
                ready.append(other)
        self.waiting = [
            other for other in self.waiting if other not in ready]
        return ready


class QueueAdder(QObject):
    """Finds the songs of what the user chooses and adds them to the queue.

    Signals:
        message: What is happening, and the milliseconds that it is shown, or
            0 if something else will be told later.
        changed: An addition has started or ended.
    """

    message = Signal(str, int)
    changed = Signal()

    def __init__(self, backend, parent=None):
        super().__init__(parent)
        self.backend = backend
        self.additions = Additions()

    def is_waiting(self):
        """Return whether there are songs that have not been added yet."""
        return bool(self.additions.waiting)

    def add(self, items, place=AT_END, newest=False):
        """Add songs, or all those of other items, to the queue.

        Args:
            items: What to add, in order.
            place: AT_END of the queue, FOLLOWING the current song, NOW to
                interrupt it, or REPLACE to play them instead of the queue.
            newest: Whether the albums of an artist go from the newest to the
                oldest, instead of from the oldest to the newest.
        """
        available = [item for item in items
                     if item["type"] not in SONG_TYPES or item["playable"]]
        if not available:
            self.message.emit(i18ncp(
                "@info:status",
                "This song is not available in Apple Music.",
                "These songs are not available in Apple Music.",
                len(items)), MESSAGE_MS)
            return
        if len(available) == 1:
            text = i18nc(
                "@info:status", "Adding “%1” to the queue…",
                available[0]["title"])
        else:
            text = i18ncp(
                "@info:status", "Adding %1 item to the queue…",
                "Adding %1 items to the queue…", len(available))
        self.message.emit(text, 0)
        addition = self.additions.start(place)
        self.changed.emit()
        collect_songs(
            self.backend, available,
            lambda songs, *result: self._finish(
                addition, songs, self._describe(available, songs, *result)),
            newest)

    def cancel_last(self):
        """Forget the last addition whose songs have not arrived yet.

        Returns:
            Whether there was one.
        """
        if not self.additions.waiting:
            return False
        self.additions.waiting.pop()
        self.message.emit(
            i18nc("@info:status", "Those songs will not be added."),
            MESSAGE_MS)
        self.changed.emit()
        return True

    def _finish(self, addition, songs, message):
        """Add to the queue the songs that do not have to wait for others."""
        for ready in self.additions.finish(addition, songs, message):
            if ready.songs:
                ids = [song["id"] for song in ready.songs]
                catalog_ids = [
                    song["catalogId"] or song["id"] for song in ready.songs]
                if ready.place == REPLACE:
                    self.backend.command("replace", ids, catalog_ids)
                else:
                    self.backend.command(
                        "enqueue", ids, catalog_ids, ready.place)
            self.message.emit(ready.message, MESSAGE_MS)
        self.changed.emit()

    @staticmethod
    def _describe(items, songs, errors, is_cut):
        """Return how an addition has ended."""
        title = items[0]["title"]
        if errors:
            return i18nc(
                "@info:status", "Some songs could not be added: %1", errors[0])
        if not songs:
            return (i18nc("@info:status", "“%1” has no songs to play.", title)
                    if len(items) == 1 else
                    i18nc("@info:status", "There are no songs to play."))
        if len(items) == 1 and items[0]["type"] in SONG_TYPES:
            return i18nc("@info:status", "Added to the queue: %1", title)
        text = i18ncp(
            "@info:status", "%1 song added to the queue",
            "%1 songs added to the queue", len(songs))
        return cut_text(text) if is_cut else text

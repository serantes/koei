"""Years of the albums of the queue.

The date of a song is not that of its album: a song of a compilation, or one
that was a single before, is older.
"""

from PySide6.QtCore import QObject, Signal

from .discs import album_key

SONGS_PATH = "/v1/catalog/{storefront}/songs"
MAX_SONGS = 100


class AlbumYears(QObject):
    """Asks for the years that are not known yet, once for each album.

    Signals:
        changed: More years are known.
    """

    changed = Signal()

    def __init__(self, backend, parent=None):
        super().__init__(parent)
        self.backend = backend
        self.years = {}
        self.pending = set()

    def year(self, song):
        """Return the year of the album of a song, or "" if unknown."""
        return self.years.get(album_key(song), "")

    def find(self, songs):
        """Ask for the years of the albums of these songs."""
        wanted = {}
        for song in songs:
            key = album_key(song)
            if (not song["album"] or key in self.years
                    or key in self.pending or key in wanted.values()):
                continue
            if song["catalogId"]:
                wanted[song["catalogId"]] = key
            elif song["id"].isdecimal():
                wanted[song["id"]] = key
            else:
                # It is only in the library of the user.
                self.years[key] = song["released"][:4]
        ids = list(wanted)
        for start in range(0, len(ids), MAX_SONGS):
            self._ask({song_id: wanted[song_id]
                       for song_id in ids[start:start + MAX_SONGS]})

    def _ask(self, wanted):
        self.pending.update(wanted.values())

        def on_reply(reply):
            self.pending.difference_update(wanted.values())
            if "error" in reply:
                return  # They are asked for again when the queue changes.
            # Those that Apple does not know are not asked for again.
            self.years.update(dict.fromkeys(wanted.values(), ""))
            for item in reply["items"]:
                if item["id"] in wanted:
                    self.years[wanted[item["id"]]] = (
                        item["albumReleased"][:4])
            self.changed.emit()

        self.backend.request(SONGS_PATH, {
            "ids": ",".join(wanted), "include": "albums",
            "fields[albums]": "releaseDate"}, on_reply)

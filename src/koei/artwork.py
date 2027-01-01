"""Download and cache of the artwork."""

import os
from collections import OrderedDict
from functools import partial
from itertools import batched

from PySide6.QtCore import (
    QObject,
    QStandardPaths,
    Qt,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import QPixmap
from PySide6.QtNetwork import (
    QNetworkAccessManager,
    QNetworkCacheMetaData,
    QNetworkDiskCache,
    QNetworkReply,
    QNetworkRequest,
)

from .constants import LIBRARY_PREFIX
from .utils import artwork_url

# What the signed addresses have. They are those of the covers of the songs
# that the user has uploaded, and they expire in a day.
SIGNATURE = "X-Amz-Signature"
LIBRARY_SONGS = "/v1/me/library/songs"
# Songs that can be asked for at once.
MAX_IDS = 300
# The uploaded covers have only one size. This is for those that are not
# uploaded ones any more when they are asked for again.
RENEWED_SIZE = 600
# Time to gather the covers that need another address.
GATHER_MS = 300
TIMEOUT_MS = 30000
# Memory for the pictures: some 2000 of those of the lists, which are many more
# than those that fit on the screen.
MAX_BYTES = 64 * 2**20
# Disk for them. Each uploaded song has its own cover, of some 150 KB.
MAX_DISK_BYTES = 200 * 2**20
# Waits before a download that has failed can be repeated. Each one is twice
# the previous one, up to the longest.
RETRY_MS = 30000
MAX_RETRY_MS = 300000
# Refusals that do not last. Neither do those from 500.
BUSY_STATUSES = (408, 429)


def picture_bytes(pixmap):
    """Return the memory that a picture takes."""
    return pixmap.width() * pixmap.height() * pixmap.depth() // 8


class ArtworkLoader(QObject):
    """Downloads artwork and keeps it in memory and on disk.

    Each picture is on disk as it came, and in memory with the sizes that are
    shown. When these take too much, those that have not been asked for in the
    longest time are dropped, and they come back from the disk if they are
    asked for again.

    A picture with a signed address is kept with its address without the
    signature, because each signature is different. When it has expired, the
    song is asked for again, and it comes with a new one.

    Signals:
        loaded: A picture has arrived, or it can be asked for again because
            its download had failed.
    """

    loaded = Signal(str)

    def __init__(self, backend, parent=None):
        super().__init__(parent)
        self.backend = backend
        # Pictures in memory, by their key and size, in the order in which they
        # were last asked for.
        self.pixmaps = OrderedDict()
        self.used_bytes = 0
        # Those that have not arrived, which may not exist.
        self.asked = set()
        # Sizes that wait for the download of each picture.
        self.waiting = {}
        # Times that each picture has failed.
        self.failures = {}
        # Songs of the pictures that need another address.
        self.expired = {}
        self.manager = QNetworkAccessManager(self)
        self.manager.setTransferTimeout(TIMEOUT_MS)
        # The manager does not use it, because it would ask again for the old
        # pictures, and would keep the signatures.
        self.cache = QNetworkDiskCache(self)
        self.cache.setCacheDirectory(os.path.join(
            QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.CacheLocation), "artwork"))
        self.cache.setMaximumCacheSize(MAX_DISK_BYTES)
        self.renew_timer = QTimer(self, singleShot=True, interval=GATHER_MS)
        self.renew_timer.timeout.connect(self._renew)
        backend.ready.connect(lambda _authorized: self._renew())

    def get(self, item, size):
        """Return the artwork of an item, or None until it has arrived."""
        url = artwork_url(item["artwork"], size)
        if not url:
            return None
        key = url.partition("?")[0] if SIGNATURE in url else url
        if (key, size) in self.pixmaps:
            self.pixmaps.move_to_end((key, size))
            return self.pixmaps[key, size]
        if (key, size) not in self.asked:
            self.asked.add((key, size))
            # Later, because the lists ask for it while they are drawn.
            QTimer.singleShot(
                0, self, partial(self._load, key, size, url, item["id"]))
        return None

    def _load(self, key, size, url, song_id):
        """Show a picture from the disk, or download it."""
        # Older versions kept it with its whole address.
        if (self._show(key, size, self._read(key))
                or self._show(key, size, self._read(url))):
            return
        if key in self.waiting:
            self.waiting[key].add(size)
            return
        self.waiting[key] = {size}
        self._download(key, url, song_id)

    def _read(self, address):
        """Return the bytes of a picture of the disk, if it is there."""
        device = self.cache.data(QUrl(address))
        if not device:
            return b""
        data = device.readAll()
        device.deleteLater()  # Python is not its owner.
        return data

    def _download(self, key, url, song_id=""):
        """Download a picture.

        Args:
            key: Address with which it is kept.
            url: Address from which it is downloaded.
            song_id: Song that can give another address if this has expired.
        """
        reply = self.manager.get(QNetworkRequest(QUrl(url)))
        reply.finished.connect(
            partial(self._on_finished, reply, key, url, song_id))

    def _on_finished(self, reply, key, url, song_id):
        reply.deleteLater()
        if reply.error() == QNetworkReply.NetworkError.NoError:
            data = reply.readAll()
            shown = [self._show(key, size, data)
                     for size in self.waiting.pop(key)]
            if all(shown):
                self._save(key, data)
            return
        # There is no status if the server has not been reached.
        status = reply.attribute(
            QNetworkRequest.Attribute.HttpStatusCodeAttribute) or 0
        is_refused = 400 <= status < 500 and status not in BUSY_STATUSES
        is_signed = key != url
        if is_refused and is_signed and song_id.startswith(LIBRARY_PREFIX):
            self.expired[key] = song_id
            if not self.renew_timer.isActive():
                self.renew_timer.start()
        elif is_signed or not is_refused:
            self._retry_later(key)

    def _show(self, key, size, data):
        """Keep a picture in memory and return whether it is really one."""
        pixmap = QPixmap()
        if not pixmap.loadFromData(data):
            return False
        if max(pixmap.width(), pixmap.height()) > size:
            # The uploaded covers are the same for all the sizes.
            pixmap = pixmap.scaled(
                size, size, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
        self.failures.pop(key, None)
        self.asked.discard((key, size))
        self.pixmaps[key, size] = pixmap
        self.used_bytes += picture_bytes(pixmap)
        while self.used_bytes > MAX_BYTES and len(self.pixmaps) > 1:
            _name, dropped = self.pixmaps.popitem(last=False)
            self.used_bytes -= picture_bytes(dropped)
        self.loaded.emit(key)
        return True

    def _save(self, key, data):
        """Keep a picture on disk."""
        meta = QNetworkCacheMetaData()
        meta.setUrl(QUrl(key))
        # Without its length, the cache does not accept it.
        meta.setRawHeaders(
            [(b"Content-Length", str(data.size()).encode())])
        device = self.cache.prepare(meta)
        if device:
            device.write(data)
            self.cache.insert(device)

    def _retry_later(self, key):
        """Let a picture be asked for again after a while."""
        failures = self.failures.get(key, 0)
        self.failures[key] = failures + 1
        QTimer.singleShot(
            min(RETRY_MS * 2 ** failures, MAX_RETRY_MS), self,
            partial(self._forget, key))

    def _forget(self, key):
        self.asked -= {(key, size) for size in self.waiting.pop(key)}
        self.loaded.emit(key)

    def _renew(self):
        """Ask for the songs whose covers need another address."""
        if not self.backend.has_player:
            return  # They are asked for when there is one.
        expired, self.expired = self.expired, {}
        for group in batched(expired.items(), MAX_IDS):
            songs = dict.fromkeys(song_id for _key, song_id in group)
            self.backend.request(
                LIBRARY_SONGS, {"ids": ",".join(songs)},
                partial(self._on_renewed, group))

    def _on_renewed(self, group, reply):
        """Download the covers of some songs from their new addresses."""
        urls = {item["id"]: artwork_url(item["artwork"], RENEWED_SIZE)
                for item in reply.get("items", ())}
        for key, song_id in group:
            if urls.get(song_id):
                self._download(key, urls[song_id])
            else:
                self._retry_later(key)

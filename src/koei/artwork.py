"""Download and cache of the artwork."""

import os

from PySide6.QtCore import QObject, QStandardPaths, QUrl, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtNetwork import (
    QNetworkAccessManager,
    QNetworkDiskCache,
    QNetworkReply,
    QNetworkRequest,
)

from .utils import artwork_url


class ArtworkLoader(QObject):
    """Downloads artwork and keeps it in memory and on disk."""

    loaded = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pixmaps = {}
        self.manager = QNetworkAccessManager(self)
        cache = QNetworkDiskCache(self)
        cache.setCacheDirectory(os.path.join(
            QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.CacheLocation), "artwork"))
        self.manager.setCache(cache)

    def get(self, template, size):
        """Return the artwork, or None while it is being downloaded."""
        url = artwork_url(template, size)
        if not url:
            return None
        if url not in self.pixmaps:
            self.pixmaps[url] = None
            request = QNetworkRequest(QUrl(url))
            request.setAttribute(
                QNetworkRequest.Attribute.CacheLoadControlAttribute,
                QNetworkRequest.CacheLoadControl.PreferCache)
            reply = self.manager.get(request)
            reply.finished.connect(lambda: self._on_finished(url, reply))
        return self.pixmaps[url]

    def _on_finished(self, url, reply):
        if reply.error() == QNetworkReply.NetworkError.NoError:
            pixmap = QPixmap()
            if pixmap.loadFromData(reply.readAll()):
                self.pixmaps[url] = pixmap
                self.loaded.emit(url)
        reply.deleteLater()

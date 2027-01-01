"""Queues that the user has saved, in a tree of folders."""

import json
import logging
from functools import cmp_to_key
from pathlib import Path

from PySide6.QtCore import (
    QCollator,
    QLocale,
    QModelIndex,
    QStandardPaths,
    Qt,
    Signal,
)
from PySide6.QtGui import QIcon, QStandardItem, QStandardItemModel

from .constants import SONG_TYPES
from .utils import write_file

FORMAT_VERSION = 1
# Identifier of the songs of a queue; the folders do not have it.
QUEUE_ROLE = Qt.ItemDataRole.UserRole + 1
# What the lists need to show a song and to play it.
SONG_FIELDS = (
    "id", "type", "href", "title", "artist", "album", "duration", "artwork",
    "released", "disc", "track", "playable", "catalogId")

logger = logging.getLogger(__name__)


def saved_queues_path():
    """Return the file where the queues are saved."""
    return Path(QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.AppDataLocation), "saved_queues.json")


def saved_song(song):
    """Return a song of the queue as it is saved.

    It gets the type of the lists, so it can be played from them.
    """
    return {**{field: song[field] for field in SONG_FIELDS},
            "type": SONG_TYPES[0], "playable": True}


def check_nodes(nodes):
    """Raise an exception if the content of a folder is not valid."""
    for node in nodes:
        if not isinstance(node["name"], str):
            raise TypeError("The name is not a text")
        if "songs" in node:
            for song in node["songs"]:
                for field in SONG_FIELDS:
                    song[field]
        else:
            check_nodes(node["items"])


class SavedQueuesModel(QStandardItemModel):
    """Tree of folders and queues, which is saved after each change.

    The folders go first, and everything is in alphabetical order. Two folders,
    or two queues, cannot have the same name in the same place. An invalid
    index is the top level, as in any other model.

    Signals:
        changed: The tree is not the same as before.
        save_failed: The file could not be written, with the reason.
    """

    changed = Signal()
    save_failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.songs_by_id = {}
        self.next_id = 0
        self.collator = QCollator()
        if self.collator.locale().language() == QLocale.Language.C:
            # Qt does not compare the numbers of the names in this one.
            self.collator.setLocale(QLocale(QLocale.Language.English))
        self.collator.setNumericMode(True)
        self.collator.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._load()

    @staticmethod
    def is_folder(index):
        """Return whether an index is a folder; the top level also is."""
        return not index.isValid() or index.data(QUEUE_ROLE) is None

    def songs(self, index):
        """Return the songs of a queue."""
        return self.songs_by_id[index.data(QUEUE_ROLE)]

    def children(self, folder):
        """Return the indexes of what a folder has."""
        return [self.index(row, 0, folder)
                for row in range(self.rowCount(folder))]

    def folders(self, folder=QModelIndex(), path=""):
        """Return the path and the index of the folders inside another one."""
        found = []
        for index in self.children(folder):
            if self.is_folder(index):
                name = f"{path}{index.data()}"
                found += [(name, index),
                          *self.folders(index, f"{name} / ")]
        return found

    def queues(self, index):
        """Return the queues of a folder and its subfolders, or the queue."""
        if not self.is_folder(index):
            return [index]
        return [queue for child in self.children(index)
                for queue in self.queues(child)]

    def find(self, folder, name, is_folder):
        """Return the folder or queue with a name, or an invalid index."""
        for index in self.children(folder):
            if index.data() == name and self.is_folder(index) == is_folder:
                return index
        return QModelIndex()

    def add_folder(self, parent, name):
        """Create a folder, or return the one that has that name."""
        index = self.find(parent, name, True)
        if not index.isValid():
            index = self._insert(parent, self._folder_item(name))
            self._save()
        return index

    def save_queue(self, folder, name, songs):
        """Save songs as a queue, replacing the one with the same name."""
        songs = [saved_song(song) for song in songs]
        index = self.find(folder, name, False)
        if index.isValid():
            self.songs_by_id[index.data(QUEUE_ROLE)] = songs
        else:
            index = self._insert(folder, self._queue_item(name, songs))
        self._save()
        return index

    def can_move(self, index, folder):
        """Return whether a folder is another place for an index."""
        if not self.is_folder(folder) or index.parent() == folder:
            return False
        while folder.isValid():
            if folder == index:
                return False
            folder = folder.parent()
        return True

    def rename(self, index, name):
        """Change a name and return the new index, or None if it is taken."""
        if name == index.data():
            return index
        if self.find(index.parent(), name, self.is_folder(index)).isValid():
            return None
        folder = self._item(index.parent())
        item = folder.takeRow(index.row())[0]
        item.setText(name)
        return self._put_back(folder, item)

    def move(self, index, folder):
        """Move to a folder and return the new index, or None if it is taken.

        can_move() has to be true.
        """
        if self.find(folder, index.data(), self.is_folder(index)).isValid():
            return None
        # The indexes change when the row is taken, but the items do not.
        target = self._item(folder)
        item = self._item(index.parent()).takeRow(index.row())[0]
        return self._put_back(target, item)

    def remove(self, index):
        """Remove a queue, or a folder with everything that it has."""
        for queue in self.queues(index):
            del self.songs_by_id[queue.data(QUEUE_ROLE)]
        self.removeRow(index.row(), index.parent())
        self._save()

    def _item(self, folder):
        return (self.itemFromIndex(folder) if folder.isValid()
                else self.invisibleRootItem())

    def _put_back(self, folder, item):
        index = self._insert(self.indexFromItem(folder), item)
        self._save()
        return index

    def _folder_item(self, name):
        return QStandardItem(QIcon.fromTheme("folder"), name)

    def _queue_item(self, name, songs):
        item = QStandardItem(QIcon.fromTheme("view-media-playlist"), name)
        item.setData(self.next_id, QUEUE_ROLE)
        item.setDropEnabled(False)
        self.songs_by_id[self.next_id] = songs
        self.next_id += 1
        return item

    def _compare(self, one, other):
        """Compare two pairs of whether it is a queue and its name."""
        return (one[0] - other[0]
                or self.collator.compare(one[1], other[1]))

    def _insert(self, folder, item):
        """Put an item in its place of a folder and return its index."""
        key = cmp_to_key(self._compare)
        new = key((item.data(QUEUE_ROLE) is not None, item.text()))
        row = sum(
            key((not self.is_folder(index), index.data())) <= new
            for index in self.children(folder))
        # With a list, since PySide destroys a single item after inserting it.
        self._item(folder).insertRow(row, [item])
        return self.index(row, 0, folder)

    def _load(self):
        path = saved_queues_path()
        try:
            nodes = json.loads(path.read_text("utf-8"))["items"]
            check_nodes(nodes)
        except FileNotFoundError:
            return
        except (OSError, ValueError, TypeError, KeyError):
            # It is kept, since the next change writes the file again.
            damaged = path.with_name(f"{path.name}.damaged")
            logger.warning("The saved queues could not be read; moved to %s",
                           damaged, exc_info=True)
            try:
                path.replace(damaged)
            except OSError:
                logger.warning("They could not be moved", exc_info=True)
            return
        self._add_nodes(QModelIndex(), nodes)

    def _add_nodes(self, folder, nodes):
        for node in nodes:
            if "songs" in node:
                self._insert(
                    folder, self._queue_item(node["name"], node["songs"]))
            else:
                index = self._insert(folder, self._folder_item(node["name"]))
                self._add_nodes(index, node["items"])

    def _nodes(self, folder):
        """Return the content of a folder as it is written in the file."""
        return [
            {"name": index.data(), "items": self._nodes(index)}
            if self.is_folder(index)
            else {"name": index.data(), "songs": self.songs(index)}
            for index in self.children(folder)]

    def _save(self):
        content = json.dumps(
            {"version": FORMAT_VERSION, "items": self._nodes(QModelIndex())},
            ensure_ascii=False)
        error = write_file(saved_queues_path(), content)
        self.changed.emit()
        if error:
            logger.warning("The queues could not be saved: %s", error)
            self.save_failed.emit(error)

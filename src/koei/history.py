"""History of the songs played and of the searches."""

import json

from PySide6.QtCore import QObject, Signal

DEFAULT_LIMIT = 25
MAX_LIMIT = 500


class History(QObject):
    """Latest items first, without repeating them, kept in the settings.

    Signals:
        changed: The items are not the same as before.
    """

    changed = Signal()

    def __init__(self, settings, name, identify, parent=None):
        """Load the history.

        Args:
            settings: QSettings where the items are kept.
            name: Name of the history in the settings.
            identify: Function that returns the same value for equal items.
            parent: Parent object.
        """
        super().__init__(parent)
        self.settings = settings
        self.name = name
        self.identify = identify
        self.limit = settings.value(
            f"history/{name}_limit", DEFAULT_LIMIT, int)
        self.items = self._load()

    def add(self, item):
        """Put an item first, removing its previous appearance."""
        identity = self.identify(item)
        items = [item] + [
            other for other in self.items if self.identify(other) != identity]
        self._replace(items)

    def clear(self):
        """Forget every item."""
        self._replace([])

    def set_limit(self, limit):
        """Set how many items are kept; with 0, nothing is recorded."""
        self.limit = limit
        self.settings.setValue(f"history/{self.name}_limit", limit)
        self._replace(self.items)

    def _load(self):
        try:
            items = json.loads(self.settings.value(
                f"history/{self.name}", "[]", str))
            for item in items:
                self.identify(item)
        except (ValueError, TypeError, KeyError, AttributeError):
            return []
        return items[:self.limit]

    def _replace(self, items):
        items = items[:self.limit]
        if items == self.items:
            return
        self.items = items
        self.settings.setValue(f"history/{self.name}", json.dumps(items))
        # Written now, so it is not lost if the program is killed.
        self.settings.sync()
        self.changed.emit()

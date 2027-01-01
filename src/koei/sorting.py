"""Order of the sections of the library, which is remembered for each one."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox

from .fetch import newest_first
from .i18n import i18nc
from .utils import remove_accents

# Start of the names of the orders that are made here. They need all the items
# before showing any, so they are only offered if Apple has none.
OWN_PREFIX = "koei:"
# Sections whose orders are asked to Apple.
ASKED_SECTIONS = ("artists", "albums", "songs")
SORTED_SECTIONS = (*ASKED_SECTIONS, "playlists")


def _by_text(field):
    def key(item):
        text = remove_accents(item[field]).casefold()
        return not text, text

    return lambda items: sorted(items, key=key)


def _latest_first(items):
    return sorted(items, key=lambda item: item["added"], reverse=True)


_ARRANGEMENTS = {
    "title": _by_text("title"), "artist": _by_text("artist"),
    "added": _latest_first, "released": newest_first}


def own_orders(section):
    """Return the name and the text of each order that is made here."""
    title = i18nc("@item:inlistbox order of a list", "Title")
    name = i18nc("@item:inlistbox order of a list", "Name")
    artist = i18nc("@item:inlistbox order of a list", "Artist")
    added = i18nc("@item:inlistbox order of a list", "Recently added")
    released = i18nc("@item:inlistbox order of a list", "Newest first")
    orders = {
        "artists": [("title", name)],
        "albums": [("title", title), ("artist", artist), ("added", added),
                   ("released", released)],
        "songs": [("title", title), ("artist", artist)],
        "playlists": [("title", name), ("added", added)]}[section]
    return [
        ("", i18nc("@item:inlistbox order of a list", "Default order")),
        *((OWN_PREFIX + order, text) for order, text in orders)]


class SortBox(QComboBox):
    """Orders of the section that is open, which are those of Apple or others.

    Signals:
        chosen: The user wants another order, which is already remembered.
    """

    chosen = Signal()

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.section = ""
        # Orders that Apple has given for each section, and the current one.
        self.known = {}
        self.setToolTip(i18nc("@info:tooltip", "Order of the list"))
        self.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.activated.connect(self._on_activated)
        self.hide()

    def wheelEvent(self, event):
        """Ignore the wheel, which would load the list in each order."""
        event.ignore()

    def options(self, section, params):
        """Return how to ask for a section in the order of the user.

        Args:
            section: Name of the section.
            params: Parameters of its request.

        Returns:
            The parameters, and the options of ItemModel.load().
        """
        order = self._saved(section)
        if order.startswith(OWN_PREFIX):
            return params, {
                "arrange": _ARRANGEMENTS[order.removeprefix(OWN_PREFIX)]}
        if section not in ASKED_SECTIONS:
            return params, {}
        asked = {**params, "meta": "sorts"}
        if order:
            asked["sort"] = order
        return asked, {"fallback": params}

    def set_section(self, section):
        """Show the orders of a section, or hide the box if it has none."""
        self.section = section
        self._fill()

    def set_orders(self, orders, current):
        """Keep the orders that Apple gives for the section that is open.

        Args:
            orders: Dictionaries with their "name" and "title". There are none
                if Apple does not sort it.
            current: Name of the one that the list has.
        """
        if self.section not in ASKED_SECTIONS:
            return
        self.known[self.section] = orders, current
        saved = self._saved(self.section)
        if saved and saved not in [name for name, _text in self._orders()]:
            self.settings.remove(self._setting(self.section))
        self._fill()

    @staticmethod
    def _setting(section):
        return f"sort/{section}"

    def _saved(self, section):
        order = self.settings.value(self._setting(section), "", str)
        own = order.removeprefix(OWN_PREFIX)
        return order if own == order or own in _ARRANGEMENTS else ""

    def _orders(self):
        orders, _current = self.known.get(self.section, ([], ""))
        return [(order["name"], order["title"]) for order in orders
                ] or own_orders(self.section)

    def _fill(self):
        saved = self._saved(self.section)
        # Until Apple answers, its orders are not known.
        is_known = (self.section in self.known or saved.startswith(OWN_PREFIX)
                    or self.section not in ASKED_SECTIONS)
        self.clear()
        self.setVisible(self.section in SORTED_SECTIONS and is_known)
        if self.isHidden():
            return
        for name, text in self._orders():
            self.addItem(text, name)
        _orders, current = self.known.get(self.section, ([], ""))
        self.setCurrentIndex(max(self.findData(saved or current), 0))

    def _on_activated(self, _index):
        order = self.currentData()
        if order == self._saved(self.section):
            return
        if order:
            self.settings.setValue(self._setting(self.section), order)
        else:
            self.settings.remove(self._setting(self.section))
        self.chosen.emit()

"""Searches that Apple Music suggests while the user writes one."""

from functools import partial

from PySide6.QtCore import (
    QModelIndex,
    QObject,
    QStringListModel,
    QTimer,
    Signal,
)
from PySide6.QtWidgets import QCompleter

from .constants import MAX_SUGGESTIONS

# Time without writing after which they are asked for, and letters needed.
PAUSE_MS = 300
MIN_LETTERS = 2
# Status of the requests that Apple refuses because there are too many, and
# time during which no more are made.
TOO_MANY = "429"
REST_MS = 300000


class Suggestions(QObject):
    """Shows the suggestions under the search field.

    They are only a help, so nothing is said if Apple does not give them.

    Signals:
        chosen: The user wants to search for one, which is in the field.
    """

    chosen = Signal()

    def __init__(self, backend, box, is_wanted, parent=None):
        """Follow what the user writes.

        Args:
            backend: Where the requests are made.
            box: SearchBox in which the user writes.
            is_wanted: Function that returns whether the next search can have
                suggestions.
            parent: Parent object.
        """
        super().__init__(parent)
        self.backend = backend
        self.box = box
        self.is_wanted = is_wanted
        # Suggestions for each text.
        self.known = {}
        # What the user has written, or "" if they are no longer needed.
        self.term = ""
        self.timer = QTimer(self, singleShot=True, interval=PAUSE_MS)
        self.timer.timeout.connect(self._ask)
        self.rest_timer = QTimer(self, singleShot=True, interval=REST_MS)
        self.model = QStringListModel(self)
        self.completer = QCompleter(self.model, self)
        self.completer.setCompletionMode(
            QCompleter.CompletionMode.UnfilteredPopupCompletion)
        self.completer.setMaxVisibleItems(MAX_SUGGESTIONS)
        self.completer.setWidget(box)
        self.completer.highlighted[QModelIndex].connect(self._on_highlighted)
        self.completer.activated.connect(self._on_activated)
        box.lineEdit().textEdited.connect(self._on_edited)

    def dismiss(self):
        """Hide the suggestions, also those that have not arrived yet."""
        self.term = ""
        self.timer.stop()
        self.completer.popup().hide()

    def _on_edited(self, text):
        self.term = text.strip()
        if len(self.term) < MIN_LETTERS or not self.is_wanted():
            self.dismiss()
        elif self.term in self.known:
            self.timer.stop()
            self._show()
        else:
            self.timer.start()

    def _ask(self):
        if not self.rest_timer.isActive():
            self.backend.request_suggestions(
                self.term, partial(self._on_reply, self.term))

    def _on_reply(self, term, reply):
        if "terms" in reply:
            self.known[term] = reply["terms"]
            if term == self.term:
                self._show()
        elif reply.get("status") == TOO_MANY:
            self.rest_timer.start()

    def _show(self):
        # The user may have gone somewhere else, or opened the list of the
        # previous searches.
        if not self.box.hasFocus() or self.box.view().isVisible():
            return
        self.model.setStringList([
            term for term in self.known[self.term]
            if term.casefold() != self.term.casefold()])
        self.completer.complete()

    def _on_highlighted(self, index):
        """Put in the field the one to which the keys have moved."""
        # Past the last one, what the user has written comes back.
        self.box.setEditText(index.data() if index.isValid() else self.term)

    def _on_activated(self, term):
        self.box.setEditText(term)
        self.chosen.emit()

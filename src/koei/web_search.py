"""Search on the Internet for the text that is selected in a view."""

from urllib.parse import quote_plus

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import QTextEdit

from .i18n import i18nc

# Names and addresses of the search engines, in the order of the menu. The
# text to search for goes at the end of the address.
SEARCH_ENGINES = (
    ("DuckDuckGo", "https://duckduckgo.com/?q="),
    ("Google", "https://www.google.com/search?q="),
    ("Bing", "https://www.bing.com/search?q="),
    ("Yahoo", "https://search.yahoo.com/search?p="),
    ("Brave Search", "https://search.brave.com/search?q="),
    ("Startpage", "https://www.startpage.com/sp/search?query="),
    ("Ecosia", "https://www.ecosia.org/search?q="),
    ("Qwant", "https://www.qwant.com/?q="),
)


def search_url(address, text):
    """Return the address of a search engine with the text to search for."""
    return QUrl(address + quote_plus(text))


class SearchableTextView(QTextEdit):
    """Read-only text whose menu searches for the selection in the browser."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)

    def create_menu(self):
        """Return the standard menu, with the search if there is a selection.

        The view owns the menu, which is deleted when it is closed.
        """
        menu = self.createStandardContextMenu()
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        # The selection may have several lines, that become only one.
        text = " ".join(self.textCursor().selection().toPlainText().split())
        if text:
            menu.addSeparator()
            engines = menu.addMenu(
                QIcon.fromTheme("edit-find"),
                i18nc("@action:inmenu", "&Search"))
            for name, address in SEARCH_ENGINES:
                url = search_url(address, text)
                engines.addAction(name).triggered.connect(
                    lambda _checked=False, url=url:
                    QDesktopServices.openUrl(url))
        return menu

    def contextMenuEvent(self, event):  # noqa: N802
        """Show the menu."""
        self.create_menu().popup(event.globalPos())

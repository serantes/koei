"""Tests of the search on the Internet for the selected text."""

import pytest
from PySide6.QtGui import QDesktopServices, QTextCursor

from koei.web_search import SEARCH_ENGINES, SearchableTextView


@pytest.fixture
def view(qtbot):
    """Return a view with a table, as the one of the details."""
    view = SearchableTextView()
    qtbot.addWidget(view)
    view.setHtml("<table><tr><td>Artist</td><td>Simon &amp; C+C 100% 歌"
                 "</td></tr></table>")
    return view


def engines_menu(view):
    """Return the menu of the search engines, or None."""
    # The menu is kept, or its submenus would be deleted with it.
    view.last_menu = view.create_menu()
    return next((action.menu() for action in view.last_menu.actions()
                 if action.text() == "&Search"), None)


def test_no_selection(view):
    """There is nothing to search for without a selection."""
    assert engines_menu(view) is None


def test_search(view, monkeypatch):
    """Each engine opens its address with the selected text."""
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", opened.append)
    cursor = view.document().find("Simon")
    cursor.movePosition(
        QTextCursor.MoveOperation.EndOfBlock,
        QTextCursor.MoveMode.KeepAnchor)
    view.setTextCursor(cursor)
    actions = engines_menu(view).actions()
    assert actions[0].text() == "DuckDuckGo"
    assert [action.text() for action in actions] == [
        name for name, _ in SEARCH_ENGINES]
    for action in actions:
        action.trigger()
    assert [bytes(url.toEncoded()).decode() for url in opened] == [
        address + "Simon+%26+C%2BC+100%25+%E6%AD%8C"
        for _, address in SEARCH_ENGINES]


def test_search_several_cells(view, monkeypatch):
    """The cells that are selected are searched for in one line."""
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", opened.append)
    view.selectAll()
    engines_menu(view).actions()[0].trigger()
    assert opened[0].toEncoded().data().startswith(
        b"https://duckduckgo.com/?q=Artist+Simon+%26")

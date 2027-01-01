"""Tests of how the lists are opened, loaded again, sorted and left."""

import pytest
from conftest import make_item
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMenu

from koei import model
from koei.main_window import (
    CHARTS_SECTION,
    HISTORY_SECTION,
    QUEUE_SECTION,
    SAVED_SECTION,
    MainWindow,
)
from koei.widgets import ItemDelegate

CATALOG = "/v1/catalog/{storefront}"


@pytest.fixture
def window(qtbot, backend):
    """Return a window whose user has signed in."""
    window = MainWindow(backend)
    qtbot.addWidget(window)
    backend.ready.emit(True)
    backend.set_state()
    backend.requests.clear()
    return window


def shown(window):
    """Return the identifiers of the items of the list."""
    return [item["id"] for item in window.model.items]


def paths(backend):
    """Return where the requests have been made, and forget them."""
    found = [path for path, *_rest in backend.requests]
    backend.requests.clear()
    return found


def fail(backend, **reply):
    """Answer the last request with an error."""
    backend.requests[-1][2]({"error": "Timeout", "status": "", **reply})


def menu_of(window, *rows):
    """Return the actions of the menu of some rows, by their text."""
    window.list.select_rows([*rows])
    menu = QMenu(window)
    window.fill_item_menu(menu, [window.model.items[row] for row in rows])
    return {action.text(): action for action in menu.actions()
            if not action.isSeparator()}


SONG = make_item(1, id="11", type="songs", catalogId="")
OWN_SONG = make_item(2, catalogId="")
MATCHED_SONG = make_item(3, catalogId="33")
ALBUM = make_item(4, id="44", type="albums", catalogId="",
                  href="/v1/catalog/es/albums/44")
OWN_ALBUM = make_item(5, id="l.5", type="library-albums", catalogId="",
                      href="/v1/me/library/albums/l.5")


@pytest.mark.parametrize(("item", "text", "asked"), [
    (SONG, "Go to album", [f"{CATALOG}/songs/11/albums"]),
    (SONG, "Go to artist", [f"{CATALOG}/songs/11/artists"]),
    (OWN_SONG, "Go to album", ["/v1/me/library/songs/i.2/albums"]),
    (MATCHED_SONG, "Go to artist", [
        f"{CATALOG}/songs/33/artists", "/v1/me/library/songs/i.3/artists"]),
    (ALBUM, "Go to artist", [f"{CATALOG}/albums/44/artists"]),
    (OWN_ALBUM, "Go to artist", ["/v1/me/library/albums/l.5/artists"])])
def test_where_related_items_are(window, backend, item, text, asked):
    """They are looked for in the catalog, and if not in the library."""
    window.model.set_items([item])
    action = menu_of(window, 0)[text]
    backend.requests.clear()
    action.trigger()
    requests = []
    while backend.requests:
        path, _params, reply = backend.requests.pop()
        requests.append(path)
        reply({"items": [], "next": ""})
    assert requests == asked
    assert window.statusBar().currentMessage() == (
        "Apple Music does not have it.")
    assert not window.back_stack


def test_go_to_album(window, backend):
    """Its songs are shown, and Back returns to the same list."""
    window.go_to_section("songs")
    backend.reply([OWN_SONG, MATCHED_SONG])
    menu_of(window, 1)["Go to album"].trigger()
    assert window.statusBar().currentMessage() == "Loading…"
    assert window.heading.full_text == "Songs"
    backend.reply([ALBUM])
    assert window.heading.full_text == "Song 4"
    assert not window.statusBar().currentMessage()
    assert backend.requests[-1][0] == "/v1/catalog/es/albums/44/tracks"
    backend.reply([SONG])
    assert shown(window) == ["11"] and window.sort_box.isHidden()
    window.go_back()
    assert shown(window) == ["i.2", "i.3"] and window.section == "songs"
    assert window.list.selected_rows() == [1]


def test_artists_of_a_song(window, backend):
    """If there are several, the user chooses one."""
    window.model.set_items([SONG])
    menu_of(window, 0)["Go to artist"].trigger()
    artists = [make_item(
        number, id=str(number), type="artists", title=f"Artist {number}",
        href=f"/v1/catalog/es/artists/{number}") for number in (1, 2)]
    backend.reply(artists)
    assert window.heading.full_text == "Artists of “Song 1”"
    assert shown(window) == ["1", "2"] and window.reload_button.isHidden()
    window._activate(window.model.index(1))
    assert window.heading.full_text == "Artist 2"
    window.go_back()
    assert shown(window) == ["1", "2"]
    assert window.list.selected_rows() == [1]
    window.go_back()
    assert shown(window) == ["11"]


def test_go_somewhere_else_meanwhile(window, backend):
    """What was looked for before is not opened."""
    window.model.set_items([SONG])
    menu_of(window, 0)["Go to album"].trigger()
    found = backend.requests[-1][2]
    window.go_to_section("artists")
    found({"items": [ALBUM], "next": ""})
    assert window.heading.full_text == "Artists"
    assert not window.statusBar().currentMessage()
    # Not being able to know it changes nothing.
    window.model.set_items([SONG])
    menu_of(window, 0)["Go to album"].trigger()
    fail(backend)
    assert window.statusBar().currentMessage() == "Could not load: Timeout"
    assert window.heading.full_text == "Artists"


def test_menu_of_other_items(window):
    """Only the songs and the albums lead to other lists."""
    playlist = make_item(6, type="playlists")
    window.model.set_items([playlist, SONG, ALBUM])
    assert not [text for text in menu_of(window, 0) if "Go to" in text]
    assert not [text for text in menu_of(window, 1, 2) if "Go to" in text]
    assert "Go to album" not in menu_of(window, 2)


def test_back_to_the_queue(window, backend):
    """It is shown as it is now, with the same songs selected."""
    songs = [make_item(number, type="song") for number in range(60)]
    window.show()
    backend.queue_changed.emit({"position": 0, "items": songs})
    window.go_to_section(QUEUE_SECTION)
    window.list.verticalScrollBar().setValue(1000)
    menu_of(window, 20)["Go to album"].trigger()
    backend.reply([ALBUM])
    assert window.queue_summary.isHidden()
    backend.reply([SONG])
    # The queue changes while the album is open.
    backend.queue_changed.emit({"position": 1, "items": songs[1:]})
    assert shown(window) == ["11"]
    window.go_back()
    assert window.section == QUEUE_SECTION
    assert window.heading.full_text == "Queue"
    assert window.list.selected_rows() == [19]
    assert window.list.verticalScrollBar().value() == 1000
    assert window.delegate.current_row == -1
    window._activate(window.model.index(3))
    assert backend.commands[-1] == ("jump", 3)


def test_back_to_the_history_and_the_saved_queues(window, backend):
    """Both can be left and opened again."""
    for number in (1, 2):
        backend.set_state(playback=2, item=make_item(number, type="song"))
    window.go_to_section(HISTORY_SECTION)
    menu_of(window, 1)["Go to artist"].trigger()
    backend.reply([make_item(
        9, type="artists", href="/v1/catalog/es/artists/9")])
    assert window.clear_played_button.isHidden()
    backend.set_state(playback=2, item=make_item(3, type="song"))
    window.go_back()
    assert shown(window) == ["i.3", "i.2", "i.1"]
    assert window.list.selected_rows() == [2]
    assert not window.clear_played_button.isHidden()
    window.go_to_section(SAVED_SECTION)
    window.saved_queues.opened.emit("Mix", [SONG, make_item(7)])
    assert window.saved_queues.isHidden() and window.reload_button.isHidden()
    menu_of(window, 0)["Go to album"].trigger()
    backend.reply([ALBUM])
    window.go_back()
    assert window.heading.full_text == "Mix" and len(shown(window)) == 2
    window.go_back()
    assert not window.saved_queues.isHidden()


@pytest.mark.parametrize("section", ["albums", "playlists", "recent"])
def test_back_to_a_section_without_account(window, backend, section):
    """It asks to sign in again, or it is shown if the user has done it."""
    backend.set_state(authorized=False, playback=2, item=SONG)
    for signed_in in (False, True):
        window.go_to_section(section)
        assert window.message.text() == "Sign in to see your library."
        window.go_to(SONG, "albums")
        backend.reply([ALBUM])
        backend.reply([SONG])
        backend.set_state(authorized=signed_in, playback=2, item=SONG)
        backend.requests.clear()
        window.go_back()
        assert window.section == section and not window.back_stack
        assert len(backend.requests) == signed_in
        assert window.sidebar.names[window.sidebar.currentRow()] == section


def test_back_to_a_search_that_waits(window, backend):
    """It is made if it can be made now."""
    backend.set_state(authorized=False)
    window.search_scope.setCurrentIndex(1)
    window.search.setText("term")
    window._search()
    window.open_item(ALBUM)
    backend.reply([SONG])
    window.search.setText("other")
    window.go_back()
    assert window.heading.full_text == "Results for “term”"
    assert window.message.text() == "Sign in to see your library."
    window.open_item(ALBUM)
    backend.set_state(authorized=True)
    assert window.heading.full_text == "Song 4"
    backend.requests.clear()
    window.go_back()
    (path, params, _reply), = backend.requests
    assert path == "/v1/me/library/search" and params["term"] == "term"


def test_menu_of_the_current_song(qtbot, window, backend):
    """Its album and its artist can be opened from the controls."""
    menus = []
    window.item_menu.fill = lambda menu, items: menus.append(items)
    window.show()
    for controls in (window.player, window.panel.controls):
        # Without a song, there is nothing to show.
        controls.title.customContextMenuRequested.emit(
            controls.title.rect().center())
    assert not menus
    song = make_item(3, type="song")
    backend.set_state(playback=2, item=song)
    for controls in (window.player, window.panel.controls):
        for widget in (controls.cover, controls.title, controls.subtitle):
            widget.customContextMenuRequested.emit(widget.rect().center())
    assert menus == [[song]] * 6


def test_selection_menu(window, backend):
    """The bar also has what can be done with the selected items."""
    window.model.set_items([SONG, OWN_SONG])

    def texts():
        window.menus.selection.aboutToShow.emit()
        return [action.text() for action in window.menus.selection.actions()
                if action.isEnabled() and not action.isSeparator()]

    assert texts() == []
    window.list.select_rows([0])
    assert texts()[:2] == ["Go to album", "Go to artist"]
    window.go_to_section(SAVED_SECTION)
    assert texts() == []


ARTIST = make_item(7, id="77", type="artists", title="Radiohead",
                   catalogId="", href="/v1/catalog/es/artists/77")
OWN_ARTIST = make_item(8, id="r.8", type="library-artists", catalogId="88",
                       href="/v1/me/library/artists/r.8")


def tab_texts(window):
    """Return the texts of the tabs, if they are seen."""
    return [] if window.tabs.isHidden() else [
        window.tabs.tabText(tab) for tab in range(window.tabs.count())]


def test_tabs_of_an_artist(window, backend):
    """They have its popular songs and similar artists."""
    window.model.set_items([ARTIST])
    window._activate(window.model.index(0))
    assert tab_texts(window) == ["Albums", "Popular songs", "Similar artists"]
    assert paths(backend) == ["/v1/catalog/es/artists/77/albums"]
    window.tabs.setCurrentIndex(1)
    assert backend.requests[-1][0] == f"{CATALOG}/artists/77/view/top-songs"
    backend.reply([SONG, MATCHED_SONG], "/v1/x?offset=2")
    assert window.heading.full_text == "Radiohead"
    window.list.select_rows([1])
    window.tabs.setCurrentIndex(2)
    assert paths(backend)[-1] == (
        f"{CATALOG}/artists/77/view/similar-artists")
    window.filter_bar.field.setText("x")
    # Each tab is as it was left, without asking for it again, except that
    # the albums did not arrive.
    window.tabs.setCurrentIndex(1)
    assert shown(window) == ["11", "i.3"] and not backend.requests
    assert window.list.selected_rows() == [1]
    assert not window.filter_bar.field.text()
    assert window.model.canFetchMore()
    window.tabs.setCurrentIndex(0)
    assert paths(backend) == ["/v1/catalog/es/artists/77/albums"]


@pytest.mark.parametrize("item", [0, 1])
def test_artist_with_thousands_of_albums(window, backend, item):
    """The list does not wait for them all to show the most popular ones."""
    window.model.set_items([ARTIST, OWN_ARTIST])
    window._activate(window.model.index(item))
    window.tabs.setCurrentIndex(item)
    albums = [make_item(number, id=str(number), type="albums",
                        released=f"{1900 + number % 100}")
              for number in range(350)]
    following = "/v1/catalog/es/artists/77/albums?offset="
    for start in (0, 100, 200):
        assert not shown(window) and window.message.text() == "Loading…"
        backend.reply(albums[start:start + 100], f"{following}{start + 100}")
    notice = ("There are more than 300 albums, so the most popular ones go "
              "first.")
    assert window.message.text() == notice
    assert shown(window) == [album["id"] for album in albums[:300]]
    # The others are asked for when the user gets to the end.
    count = len(backend.requests)
    window.tabs.setCurrentIndex(item + 1)
    window.tabs.setCurrentIndex(item)
    assert len(backend.requests) == count + 1
    assert window.message.text() == notice and window.model.canFetchMore()
    window.model.fetchMore()
    assert backend.requests[-1][1] == {"limit": 100, "offset": "300"}
    backend.reply(albums[300:])
    assert shown(window) == [album["id"] for album in albums]
    assert window.message.text() == notice
    assert not window.model.canFetchMore()


def test_artist_with_just_enough_albums(window, backend):
    """They can be sorted, because there are no more."""
    window.model.set_items([ARTIST])
    window._activate(window.model.index(0))
    albums = [make_item(number, id=str(number), type="albums",
                        released=f"{1900 + number}") for number in range(300)]
    backend.reply(albums)
    assert shown(window) == [str(number) for number in reversed(range(300))]
    assert window.message.isHidden() and not window.model.canFetchMore()


def test_back_to_a_tab(window, backend):
    """Another artist can be opened from one, and its tabs come back."""
    window.model.set_items([ARTIST])
    window._activate(window.model.index(0))
    window.tabs.setCurrentIndex(2)
    other = make_item(9, id="99", type="artists", title="Other",
                      href="/v1/catalog/es/artists/99")
    backend.reply([ALBUM, other])
    window._activate(window.model.index(1))
    assert window.heading.full_text == "Other"
    assert window.tabs.currentIndex() == 0
    window.go_back()
    assert window.heading.full_text == "Radiohead"
    assert window.tabs.currentIndex() == 2 and len(tab_texts(window)) == 3
    assert window.list.selected_rows() == [1]
    window.go_back()
    assert not tab_texts(window)


def test_tabs_of_an_artist_of_the_library(window, backend):
    """All its albums can be seen, if Apple knows who it is."""
    window.model.set_items([OWN_ARTIST, {**OWN_ARTIST, "catalogId": ""}])
    window._activate(window.model.index(0))
    assert tab_texts(window) == [
        "In my library", "Albums", "Popular songs", "Similar artists"]
    assert paths(backend) == ["/v1/me/library/artists/r.8/albums"]
    window.tabs.setCurrentIndex(1)
    assert paths(backend) == [f"{CATALOG}/artists/88/albums"]
    window.go_back()
    window._activate(window.model.index(1))
    assert not tab_texts(window)
    assert paths(backend) == ["/v1/me/library/artists/r.8/albums"]


def test_charts(qtbot, backend):
    """They only need the player."""
    window = MainWindow(backend)
    qtbot.addWidget(window)
    window.go_to_section(CHARTS_SECTION)
    assert window.message.text() == "Connecting to Apple Music…"
    assert not backend.requests
    backend.ready.emit(False)
    backend.set_state(authorized=False)
    (path, params, _reply), = backend.requests
    assert path == f"{CATALOG}/charts"
    assert params == {"types": "songs", "limit": 100}
    backend.reply([SONG], "/v1/catalog/es/charts?chart=x&offset=100")
    assert shown(window) == ["11"] and window.model.canFetchMore()
    assert tab_texts(window) == [
        "Songs", "Albums", "Playlists", "By country", "By city"]
    window.tabs.setCurrentIndex(3)
    backend.reply([
        make_item(number, type="playlists", group=group)
        for number, group in enumerate((
            "playlists", "dailyGlobalTopCharts", "playlists",
            "dailyGlobalTopCharts"))])
    assert shown(window) == ["i.1", "i.3"]
    # If the page is loaded again, the list stays.
    backend.requests.clear()
    backend.ready.emit(False)
    assert shown(window) == ["i.1", "i.3"] and not backend.requests


def test_reload(qtbot, window, backend):
    """The list is asked for again, as the first time."""
    window.show()
    window.go_to_section("albums")
    backend.reply([OWN_ALBUM], "/v1/me/library/albums?offset=100")
    window.model.fetchMore()
    first = backend.requests[0]
    backend.requests.clear()
    assert window.reload_button.isVisible()
    window.reload_button.click()
    assert backend.requests[-1][:2] == first[:2]
    assert window.message.text() == "Loading…"
    backend.reply([OWN_ALBUM, ALBUM])
    assert shown(window) == ["l.5", "44"]
    qtbot.keyClick(window.list, Qt.Key.Key_F5)
    assert backend.requests[-1][:2] == first[:2]
    for section in (QUEUE_SECTION, HISTORY_SECTION, SAVED_SECTION):
        window.go_to_section(section)
        assert window.reload_button.isHidden()
        assert not window.menus.reload.isEnabled()


def test_retry(window, backend):
    """What has failed is asked for at once if the user wants it."""
    window.go_to_section("songs")
    assert window.retry_button.isHidden()
    fail(backend)
    assert not window.retry_button.isHidden()
    window.retry_button.click()
    assert window.retry_button.isHidden()
    backend.reply([SONG], "/v1/me/library/songs?offset=100")
    window.model.fetchMore()
    fail(backend)
    count = len(backend.requests)
    # Only the page that is missing.
    window.retry_button.click()
    assert len(backend.requests) == count + 1
    assert backend.requests[-1][1]["offset"] == "100"
    assert shown(window) == ["11"]
    backend.reply([OWN_SONG])
    assert shown(window) == ["11", "i.2"] and window.message.isHidden()


def test_retry_an_album(window, backend):
    """The lists that are shown at once are asked for from the start."""
    window.open_item(ALBUM)
    fail(backend)
    assert window.message.text() == "Could not load: Timeout"
    window.retry_button.click()
    backend.reply([SONG])
    assert shown(window) == ["11"] and window.retry_button.isHidden()


def test_back_to_a_list_that_failed(window, backend):
    """It is asked for again, as if it had been interrupted."""
    backend.set_state(playback=2, item=SONG)
    for end in (fail, lambda _backend: None):
        window.go_to_section("songs")
        end(backend)
        window.open_item(ALBUM)
        backend.requests.clear()
        window.go_back()
        assert paths(backend) == ["/v1/me/library/songs"]
        assert window.message.text() == "Loading…"
    # But not if it has nothing.
    window.go_to_section("songs")
    backend.reply([])
    window.open_item(ALBUM)
    backend.requests.clear()
    window.go_back()
    assert not backend.requests and window.message.text() == "No results."


SORTS = [{"name": "name", "title": "Title"},
         {"name": "-dateAdded", "title": "Recently Added"}]


def sorted_reply(backend, items, sorts=SORTS, sort="name"):
    """Answer the last request with the orders of Apple too."""
    backend.requests[-1][2]({
        "items": items, "next": "", "sorts": sorts, "sort": sort})


def orders(window):
    """Return the orders that the user can choose, if any."""
    box = window.sort_box
    return [] if box.isHidden() else [
        box.itemText(row) for row in range(box.count())]


def choose_order(window, text):
    """Choose an order of the box."""
    row = window.sort_box.findText(text)
    window.sort_box.setCurrentIndex(row)
    window.sort_box.activated.emit(row)


def test_order_of_apple(window, backend, settings):
    """The library is in the order that the user has chosen before."""
    window.go_to_section("albums")
    assert backend.requests[-1][1] == {"limit": 100, "meta": "sorts"}
    assert orders(window) == []
    sorted_reply(backend, [OWN_ALBUM])
    assert orders(window) == ["Title", "Recently Added"]
    assert window.sort_box.currentText() == "Title"
    choose_order(window, "Recently Added")
    assert backend.requests[-1][1]["sort"] == "-dateAdded"
    sorted_reply(backend, [OWN_ALBUM], sort="-dateAdded")
    assert window.sort_box.currentText() == "Recently Added"
    window.go_to_section("songs")
    assert "sort" not in backend.requests[-1][1]
    sorted_reply(backend, [OWN_SONG])
    window._activate(window.model.index(0))
    window.go_to_section("albums")
    assert backend.requests[-1][1]["sort"] == "-dateAdded"
    # They are known from the other time.
    assert window.sort_box.currentText() == "Recently Added"
    sorted_reply(backend, [OWN_ALBUM], sort="-dateAdded")
    window._activate(window.model.index(0))
    assert orders(window) == []
    window.go_back()
    assert window.sort_box.currentText() == "Recently Added"
    assert settings.value("sort/albums") == "-dateAdded"
    window.go_to_section(QUEUE_SECTION)
    assert orders(window) == []


@pytest.mark.parametrize("saved", ["", "-dateAdded"])
def test_order_that_apple_refuses(window, backend, settings, saved):
    """The library is shown anyway, and it can be sorted here."""
    if saved:
        settings.setValue("sort/albums", saved)
    window.go_to_section("albums")
    fail(backend, status="400")
    assert backend.requests[-1][1] == {"limit": 100}
    assert not window.model.has_failed
    albums = [
        make_item(1, title="beta", artist="Zoe", released="2001"),
        make_item(2, title="Álbum", artist="Ana", released="1999",
                  added="2024"),
        make_item(3, title="Casa", artist="", released="", added="2025")]
    albums = [{"added": "", **album} for album in albums]
    backend.reply(albums)
    assert orders(window) == ["Default order", "Title", "Artist",
                              "Recently added", "Newest first"]
    assert window.sort_box.currentText() == "Default order"
    assert settings.value("sort/albums") is None
    for text, expected in (
            ("Title", ["i.2", "i.1", "i.3"]),
            ("Artist", ["i.2", "i.1", "i.3"]),
            ("Recently added", ["i.3", "i.2", "i.1"]),
            ("Newest first", ["i.1", "i.2", "i.3"])):
        choose_order(window, text)
        assert backend.requests[-1][1] == {"limit": 100}
        # All the pages are needed.
        backend.reply(albums[:1], "/v1/me/library/albums?offset=100")
        assert not shown(window)
        backend.reply(albums[1:])
        assert shown(window) == expected
        assert window.sort_box.currentText() == text
    choose_order(window, "Default order")
    assert settings.value("sort/albums") is None
    assert backend.requests[-1][1]["meta"] == "sorts"


def test_order_of_the_playlists(window, backend):
    """Apple does not sort them."""
    window.go_to_section("playlists")
    assert backend.requests[-1][1] == {"limit": 100}
    assert orders(window) == ["Default order", "Name", "Recently added"]
    backend.set_state(authorized=False)
    assert orders(window) == []


@pytest.mark.parametrize("saved", ["koei:other", "koei:added"])
def test_unknown_order(window, backend, settings, saved):
    """One of another version, or of another list, is not used."""
    settings.setValue("sort/artists", saved)
    window.go_to_section("artists")
    fail(backend, status="400")
    backend.reply([])
    assert window.sort_box.currentText() == "Default order"


def test_page_that_fails_for_another_reason(window, backend, monkeypatch):
    """The order is not forgotten if Apple does not answer."""
    monkeypatch.setattr(model, "RETRY_MS", 100000)
    window.go_to_section("albums")
    count = len(backend.requests)
    fail(backend, status="500")
    assert len(backend.requests) == count and window.model.has_failed


def test_explicit_mark(window, monkeypatch):
    """It goes after the title, which leaves it some space."""
    marks, titles = [], []
    draw = ItemDelegate._draw_explicit

    def draw_explicit(painter, rect, title):
        left = draw(painter, rect, title)
        marks.append((title, rect.width() - left.width()))
        return left

    monkeypatch.setattr(
        ItemDelegate, "_draw_explicit", staticmethod(draw_explicit))
    monkeypatch.setattr(ItemDelegate, "_draw_line", staticmethod(
        lambda _painter, rect, text: titles.append((text, rect.width()))))
    window.model.set_items([
        {**SONG, "explicit": True}, {**OWN_SONG, "explicit": False},
        MATCHED_SONG, {**ALBUM, "title": "Long " * 90, "explicit": True}])
    window.list.viewport().grab()
    assert [title for title, _space in marks] == ["Song 1", "Long " * 90]
    assert all(10 < space < 30 for _title, space in marks)
    widths = dict(titles)
    assert widths["Long " * 90] < widths["Song 2"]


def test_explicit_in_the_details(window, backend):
    """The details of the song say it too."""
    backend.set_state(playback=2, item={**SONG, "explicit": True})
    assert ("Content", "Explicit") in window.panel.details
    backend.set_state(playback=2, item=OWN_SONG)
    assert "Content" not in dict(window.panel.details)

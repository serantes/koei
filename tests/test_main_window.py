"""Tests of the window, the list and the playback controls."""

import pytest
from conftest import make_item
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMenu

from koei import model
from koei.additions import AT_END, FOLLOWING, NOW, REPLACE
from koei.main_window import QUEUE_SECTION, MainWindow


@pytest.fixture
def window(qtbot, backend):
    """Return a window whose user has signed in."""
    window = MainWindow(backend)
    qtbot.addWidget(window)
    backend.ready.emit(True)
    backend.set_state()
    return window


def test_signed_out(qtbot, backend):
    """The library is not requested without a session."""
    window = MainWindow(backend)
    qtbot.addWidget(window)
    backend.ready.emit(False)
    backend.set_state(authorized=False)
    assert not window.notice.isHidden()
    assert not backend.requests
    assert window.message.text() == "Sign in to see your library."


def test_library_pages(window, backend):
    """The next page keeps the parameters and is added to the list."""
    assert backend.requests[-1][0] == "/v1/me/library/recently-added"
    backend.reply([make_item(1)], "/v1/me/library/recently-added?offset=25")
    assert window.model.canFetchMore()
    window.model.fetchMore()
    path, params, _callback = backend.requests[-1]
    assert path == "/v1/me/library/recently-added"
    assert params == {"limit": 25, "offset": "25"}
    backend.reply([make_item(2)])
    assert [item["id"] for item in window.model.items] == ["i.1", "i.2"]
    assert not window.model.canFetchMore()


def test_page_that_fails(qtbot, window, backend, monkeypatch):
    """It is asked for again later, so that the list is not cut."""
    monkeypatch.setattr(model, "RETRY_MS", 50)
    backend.reply([make_item(1)], "/v1/me/library/recently-added?offset=25")
    window.model.fetchMore()
    for _attempt in range(2):
        count = len(backend.requests)
        backend.requests[-1][2]({"error": "Timeout"})
        assert window.message.text() == "Could not load: Timeout"
        # Not at once, since the view asks for more whenever it changes.
        assert not window.model.canFetchMore()
        qtbot.waitUntil(lambda count=count: len(backend.requests) > count)
        assert backend.requests[-1][1]["offset"] == "25"
    backend.reply([make_item(2)])
    assert [item["id"] for item in window.model.items] == ["i.1", "i.2"]
    assert window.message.isHidden()
    assert not window.model.failures


def test_failures_do_not_repeat_for_ever(qtbot, window, backend, monkeypatch):
    """After some of them, the user has to go to the end of the list."""
    monkeypatch.setattr(model, "RETRY_MS", 1)
    monkeypatch.setattr(model, "MAX_RETRIES", 2)
    backend.requests.clear()
    window._open_section("songs")
    for count in range(1, 4):
        qtbot.waitUntil(lambda count=count: len(backend.requests) == count)
        backend.requests[-1][2]({"error": "Timeout"})
    qtbot.waitUntil(window.model.canFetchMore)
    qtbot.wait(50)
    assert len(backend.requests) == 3


def test_long_titles(window):
    """They do not make the window wider."""
    window.show()
    width = window.minimumSizeHint().width()
    window.open_item(make_item(
        1, type="albums", title="Long title " * 50, href="/v1/x"))
    assert window.minimumSizeHint().width() == width
    assert window.heading.full_text == "Long title " * 50
    assert window.heading.text().endswith("…")


def test_old_reply_is_ignored(window, backend):
    """A reply that arrives after changing the section is not shown."""
    old = backend.requests[-1][2]
    window._open_section("songs")
    old({"items": [make_item(1)], "next": ""})
    assert window.model.rowCount() == 0


def test_song_is_added_to_queue(window, backend):
    """Choosing a song adds it to the queue, if it can be played."""
    backend.reply([
        make_item(1), make_item(2, playable=False), make_item(3, catalogId="")
    ])
    window._activate(window.model.index(0))
    assert backend.commands[-1] == ("enqueue", ["i.1"], ["1"], "end")
    window._activate(window.model.index(2))
    assert backend.commands[-1] == ("enqueue", ["i.3"], ["i.3"], "end")
    count = len(backend.commands)
    window._activate(window.model.index(1))
    assert len(backend.commands) == count


def test_open_album_and_go_back(window, backend):
    """An album shows its songs, and Back returns to the same place."""
    window.show()
    bar = window.list.verticalScrollBar()
    backend.reply([make_item(
        number, type="library-albums",
        href=f"/v1/me/library/albums/l.{number}?l=es")
        for number in range(50)], "/v1/me/library/recently-added?offset=50")
    window.list.scrollTo(
        window.model.index(20), window.list.ScrollHint.PositionAtCenter)
    place = bar.value()
    window._activate(window.model.index(20))
    assert backend.requests[-1][0] == "/v1/me/library/albums/l.20/tracks"
    assert window.back_button.isEnabled()
    backend.reply([make_item(1)])
    assert window.heading.full_text == "Song 20"
    count = len(backend.requests)
    window.go_back()
    assert not window.back_button.isEnabled()
    assert window.heading.full_text == "Recently added"
    assert window.model.rowCount() == 50
    assert window.list.selected_rows() == [20]
    assert bar.value() == place > 0
    # Nothing is asked for again, but the list goes on from where it was.
    assert len(backend.requests) == count
    bar.setValue(bar.maximum())
    window.model.fetchMore()
    assert backend.requests[-1][1]["offset"] == "50"
    backend.reply([make_item(51)])
    assert window.model.rowCount() == 51


def test_back_while_the_album_loads(window, backend):
    """The songs that arrive late do not replace the list."""
    backend.reply([make_item(1, type="library-albums", href="/v1/x")])
    window._activate(window.model.index(0))
    window.go_back()
    assert window.message.isHidden()
    backend.reply([make_item(2), make_item(3)])
    assert [item["id"] for item in window.model.items] == ["i.1"]


def test_sidebar_keys(qtbot, window, backend):
    """The keys open a section, but not those that they pass through."""
    sidebar = window.sidebar
    sidebar.key_timer.setInterval(50)
    window.go_to_section("artists")
    backend.requests.clear()
    for _ in range(2):
        qtbot.keyClick(sidebar, Qt.Key.Key_Down)
    assert window.section == "artists"
    qtbot.waitUntil(lambda: window.section == "songs")
    qtbot.keyClick(sidebar, Qt.Key.Key_Down)
    qtbot.keyClick(sidebar, Qt.Key.Key_Return)
    assert window.section == "playlists"
    # What is opened in another way is not replaced later.
    qtbot.keyClick(sidebar, Qt.Key.Key_Up)
    window.go_to_section("albums")
    qtbot.wait(150)
    assert window.section == "albums"
    assert sidebar.currentItem().text() == "Albums"
    assert [path.split("/")[-1] for path, *_rest in backend.requests] == [
        "songs", "playlists", "albums"]


def test_sidebar_click(qtbot, window, backend):
    """A click opens a section, or asks for it again if it is open."""
    sidebar = window.sidebar
    window.show()
    backend.requests.clear()
    for _ in range(2):
        qtbot.mouseClick(
            sidebar.viewport(), Qt.MouseButton.LeftButton,
            pos=sidebar.visualItemRect(sidebar.item(1)).center())
        assert window.section == "albums"
    assert len(backend.requests) == 2


def test_search(window, backend):
    """The search uses the chosen scope and type, which are all at first."""
    window.search.setText(" term ")
    window._search()
    path, params, _callback = backend.requests[-1]
    assert path == "/v1/catalog/{storefront}/search"
    assert params["term"] == "term"
    assert params["types"] == "artists,albums,songs,playlists"
    window.search_scope.setCurrentIndex(1)
    choose_type(window, "songs")
    window._search()
    path, params, _callback = backend.requests[-1]
    assert path == "/v1/me/library/search"
    assert params["types"] == "library-songs"


def test_queue(window, backend):
    """The queue follows the player and jumps to a song."""
    window._open_section(QUEUE_SECTION)
    backend.queue_changed.emit(
        {"position": 0, "items": [make_item(1), make_item(2)]})
    assert window.model.rowCount() == 2
    window._activate(window.model.index(1))
    assert backend.commands[-1] == ("jump", 1)


def test_player_bar(window, backend):
    """The controls show the state without sending it back."""
    backend.commands.clear()
    backend.set_state(
        playback=2, item=make_item(1), position=65, duration=200, volume=0.5)
    bar = window.player
    assert bar.title.full_text == "Song 1"
    assert bar.elapsed.text() == "1:05"
    assert bar.volume.value() == 50
    assert bar.play_button.toolTip() == "Pause"
    assert window.windowTitle() == "Song 1 - Artist"
    assert not backend.commands
    bar.repeat_button.click()
    assert backend.commands == [("repeat", 2)]


def test_missing_support(window, backend):
    """What playback needs is shown to the user."""
    backend.support_checked.emit({"widevine": True, "aac": False})
    assert "AAC" in window.statusBar().currentMessage()
    assert "Widevine" not in window.statusBar().currentMessage()


def test_paint(window, backend):
    """The rows are drawn."""
    backend.reply([make_item(1), make_item(2, playable=False)])
    window.show()
    assert not window.grab().isNull()


def test_artists(window, backend):
    """An artist opens its albums, and an album its songs."""
    window.go_to_section("artists")
    assert backend.requests[-1][0] == "/v1/me/library/artists"
    backend.reply([make_item(
        1, type="library-artists", href="/v1/me/library/artists/r.1")])
    window._activate(window.model.index(0))
    assert backend.requests[-1][0] == "/v1/me/library/artists/r.1/albums"
    backend.reply([make_item(
        2, type="library-albums", href="/v1/me/library/albums/l.2")])
    window._activate(window.model.index(0))
    assert backend.requests[-1][0] == "/v1/me/library/albums/l.2/tracks"
    backend.reply([])
    assert window.message.text() == "No results."
    window.go_back()
    assert [item["id"] for item in window.model.items] == ["i.2"]
    assert window.message.isHidden()
    window.go_back()
    assert [item["id"] for item in window.model.items] == ["i.1"]
    assert window.heading.full_text == "Artists"


def choose_type(window, kind):
    """Choose what to search for."""
    window.search_type.setCurrentIndex(window.search_type.findData(kind))


def search(window, term, kind="songs", scope="catalog"):
    """Search for something."""
    choose_type(window, kind)
    window.search_scope.setCurrentIndex(window.search_scope.findData(scope))
    window.search.setText(term)
    window._search()


def shown(window):
    """Return the identifiers of the items of the list."""
    return [item["id"] for item in window.model.items]


NEXT_PAGE = "/v1/catalog/es/search?offset=25"
NOTICE = "Nothing has all the words of the search. This is what Apple Music" \
    " finds."


def test_search_types(window, backend):
    """Each type of search asks for its own kind of items."""
    for kind, expected in (
            ("songs", "songs"), ("albums", "albums"), ("artists", "artists"),
            ("albumartist", "artists"), ("playlists", "playlists")):
        search(window, "term", kind)
        assert backend.requests[-1][1]["types"] == expected
        search(window, "term", kind, "library")
        assert backend.requests[-1][1]["types"] == "library-" + (
            "albums" if kind == "albumartist" else kind)


def make_artist(number, name):
    """Return an artist of the catalog."""
    return make_item(number, type="artists", title=name, artist="",
                     href=f"/v1/catalog/es/artists/{number}")


def make_album(number, artist, **changes):
    """Return an album of the catalog."""
    return make_item(number, type="albums", artist=artist,
                     href=f"/v1/catalog/es/albums/{number}", **changes)


def test_search_album_artist(window, backend):
    """All the albums of the artist go first, also after going back."""
    search(window, "guns and roses", "albumartist")
    assert window.message.text() == "Loading…"
    backend.reply([make_artist(1, "Guns N’ Roses")])
    assert backend.requests[-1][0] == "/v1/catalog/es/artists/1/albums"
    backend.reply([make_album(2, "Guns N’ Roses", released="1987"),
                   make_album(3, "Guns N’ Roses", released="1991")])
    assert shown(window) == ["i.3", "i.2"] and window.message.isHidden()
    window._activate(window.model.index(0))
    window.go_back()
    assert shown(window) == ["i.3", "i.2"]
    # Then, those of other artists with the same words.
    window.model.fetchMore()
    path, params, _reply = backend.requests[-1]
    assert path == "/v1/catalog/{storefront}/search"
    assert params["types"] == "albums"
    backend.reply([
        make_album(4, "Various Artists", title="Guns N’ Roses"),
        make_album(2, "Guns N’ Roses"),
        make_album(5, "Guns & Roses Tribute")])
    assert shown(window) == ["i.3", "i.2", "i.5"]


def make_playlist(number, **changes):
    """Return a playlist of the catalog."""
    return make_item(number, type="playlists",
                     href=f"/v1/catalog/es/playlists/{number}", **changes)


def results(songs=7, albums=2, others=3):
    """Return what Apple finds with all the types, for the word "one"."""
    return [
        *(make_item(number, type="songs", title=f"One {number}")
          for number in range(songs)),
        *(make_album(100 + number, "One") for number in range(albums)),
        make_album(150, "Other"),
        *(make_playlist(200 + number) for number in range(others))]


def test_search_everything(window, backend):
    """The best results of each type are shown, in the order of Apple."""
    search(window, "one", "all")
    assert window.sidebar.currentRow() == -1
    backend.reply(results())
    assert shown(window) == [
        "songs", "i.0", "i.1", "i.2", "i.3", "i.4",
        # The artist is enough here, since the artist is searched for too.
        "albums", "i.100", "i.101",
        "playlists", "i.200", "i.201", "i.202"]
    headers = [item for item in window.model.items
               if item["type"] == "header"]
    assert [(item["title"], item["hasMore"]) for item in headers] == [
        ("Songs", True), ("Albums", False), ("Playlists", False)]
    assert window.message.isHidden() and not window.model.canFetchMore()
    search(window, "one", "all", "library")
    path, params, _reply = backend.requests[-1]
    assert path == "/v1/me/library/search"
    assert params["types"] == (
        "library-artists,library-albums,library-songs,library-playlists")
    assert params["include[library-artists]"] == "catalog"
    backend.reply([make_item(1, title="One"), make_item(
        2, type="library-artists"), make_item(3, type="stations")])
    assert shown(window) == ["songs", "i.1", "artists", "i.2"]


def test_search_everything_with_a_single_type(window, backend):
    """Only some results are needed, although Apple has more of them."""
    search(window, "one", "all")
    count = len(backend.requests)
    backend.reply([make_item(number, type="songs", title="One")
                   for number in range(25)], NEXT_PAGE)
    assert len(backend.requests) == count and len(shown(window)) == 6
    assert window.model.items[0]["hasMore"]
    search(window, "one", "all")
    backend.reply([])
    assert window.message.text() == "No results."


def test_search_everything_without_matches(window, backend):
    """Each group has what Apple finds if nothing has all the words."""
    search(window, "one rapsody", "all")
    best = make_item(1, type="songs", title="One Rhapsody")
    backend.reply([
        best, make_item(2, type="songs", title="Other"),
        make_item(3, type="songs", title="One Rapsody"),
        make_album(4, "Other"), make_album(5, "Someone")])
    assert shown(window) == ["songs", "i.1", "i.3", "albums", "i.4", "i.5"]


def test_open_a_group(qtbot, window, backend):
    """All the results of a type are shown, and Back returns to them all."""
    window.show()
    search(window, "one", "all")
    backend.reply(results(albums=8))
    area = window.list.viewport()

    def click(row, method=qtbot.mouseClick):
        rect = window.list.visualRect(window.model.index(row))
        method(area, Qt.MouseButton.LeftButton, pos=rect.center())

    count = len(backend.requests)
    click(6)
    path, params, _reply = backend.requests[-1]
    assert len(backend.requests) == count + 1
    assert path == "/v1/catalog/{storefront}/search"
    assert params["term"] == "one" and params["types"] == "albums"
    assert window.heading.full_text == "Results for “one” · Albums"
    # The ones of the group are there too.
    backend.reply([make_album(100, "One"), make_album(7, "Other")], NEXT_PAGE)
    assert shown(window) == ["i.100"] and window.model.canFetchMore()
    assert window.search_type.currentData() == "all"
    window.go_back()
    assert window.heading.full_text == "Results for “one”"
    assert len(shown(window)) == 16 and len(backend.requests) == count + 1
    # The playlists are all there.
    window.list.scrollToBottom()
    click(12)
    assert len(backend.requests) == count + 1 and not window.back_stack
    # A click on the others only selects them.
    click(13)
    assert window.list.selected_rows() == [13] and not window.back_stack
    window.list.setCurrentIndex(window.model.index(0))
    qtbot.keyClick(window.list, Qt.Key.Key_Return)
    assert backend.requests[-1][1]["types"] == "songs"


def test_group_of_the_library(window, backend):
    """The complete list is searched for in the same place."""
    search(window, "one", "all", "library")
    backend.reply([make_item(number, type="library-playlists")
                   for number in range(6)])
    window.search_scope.setCurrentIndex(0)
    window._activate(window.model.index(0))
    path, params, _reply = backend.requests[-1]
    assert path == "/v1/me/library/search"
    assert params["types"] == "library-playlists"


def test_rows_of_the_groups(window, backend):
    """They are not results: they have no menu and cannot be selected."""
    window.show()
    search(window, "one", "all")
    backend.reply(results())
    window.list.selectAll()
    assert window.list.selected_rows() == [1, 2, 3, 4, 5, 7, 8, 10, 11, 12]
    area = window.list.visualRect(window.model.index(0))
    window.list.customContextMenuRequested.emit(area.center())
    assert not [menu for menu in window.findChildren(QMenu)
                if menu.isVisible()]
    window.filter_bar.field.setText("song")
    assert window.list.visible_rows() == [7, 8, 10, 11, 12]
    window.filter_bar.field.clear()
    assert window.list.grab().toImage().width()


@pytest.mark.parametrize("artists", [
    [], [make_artist(1, "Wolfgang Amadeus Mozart")]])
def test_search_albums_of_several_artists(window, backend, artists):
    """Without an artist with that name, the albums are searched for."""
    search(window, "mozart karajan", "albumartist")
    backend.reply(artists)
    assert backend.requests[-1][1]["types"] == "albums"
    backend.reply([make_album(1, "Mozart")], NEXT_PAGE)
    backend.reply([make_album(2, "Mozart & Herbert von Karajan")])
    assert shown(window) == ["i.2"]


def test_search_album_artist_with_an_error(window, backend):
    """What fails is not taken as an artist without albums."""
    search(window, "radiohead", "albumartist")
    backend.reply([make_artist(1, "Radiohead")])
    backend.requests[-1][2]({"error": "Timeout"})
    assert backend.requests[-1][1]["types"] == "albums"
    backend.requests[-1][2]({"error": "Timeout"})
    assert window.message.text() == "Could not load: Timeout"


def test_search_artist_with_many_albums(window, backend):
    """Only the most popular ones are loaded before showing them."""
    search(window, "mozart", "albumartist")
    backend.reply([make_artist(1, "Wolfgang Amadeus Mozart")])
    for page in range(3):
        backend.reply([
            make_album(page * 100 + number, "Mozart", released=str(number))
            for number in range(100)], "/v1/catalog/es/artists/1/albums?o=1")
    assert window.model.rowCount() == 300
    assert shown(window)[:2] == ["i.0", "i.1"]


@pytest.mark.parametrize(("scope", "pages"), [("catalog", 2), ("library", 8)])
def test_search_without_matches(window, backend, scope, pages):
    """What Apple finds is shown, and not filtered any longer."""
    search(window, "bohemian rapsody", scope=scope)
    count = len(backend.requests)
    for page in range(pages):
        assert window.model.rowCount() == 0
        backend.reply([make_item(page)], NEXT_PAGE)
    assert len(backend.requests) == count + pages - 1
    assert len(shown(window)) == pages
    assert window.message.text() == NOTICE
    window.model.fetchMore()
    backend.reply([make_item(50)])
    assert shown(window)[-1] == "i.50" and window.message.text() == NOTICE
    search(window, "other")
    assert window.message.text() == "Loading…"
    backend.reply([])
    assert window.message.text() == "No results."


def test_search_keeps_the_best_result(window, backend):
    """The first one is shown if it only has the words in another script."""
    best = make_item(1, title="夜に駆ける", artist="YOASOBI", album="THE BOOK")
    right = make_item(2, title="Yoru Ni Kakeru", artist="Yoasobi Cover")
    other = make_item(3, title="怪物", artist="YOASOBI")
    search(window, "yoasobi yoru ni kakeru")
    backend.reply([best, right, other], NEXT_PAGE)
    assert window.model.items == [best, right]
    assert window.message.isHidden()
    # Later pages have no best result.
    window.model.fetchMore()
    backend.reply([other, right])
    assert window.model.items == [best, right, right]
    # The album explains it, and it is not what the user asks for.
    search(window, "ok computer")
    backend.reply([
        make_item(1, title="Karma Police", album="OK Computer"),
        make_item(2, title="OK Computer")])
    assert shown(window) == ["i.2"]


def test_search_library_signed_out(qtbot, backend):
    """The search waits for the player, and then for the account."""
    window = MainWindow(backend)
    qtbot.addWidget(window)
    search(window, "term", scope="library")
    assert window.message.text() == "Connecting to Apple Music…"
    assert window.heading.full_text == "Results for “term”"
    backend.ready.emit(False)
    backend.set_state(authorized=False)
    assert window.message.text() == "Sign in to see your library."
    assert not backend.requests
    window.search.setText("something else")
    backend.set_state(authorized=True)
    (path, params, _reply), = backend.requests
    assert path == "/v1/me/library/search" and params["term"] == "term"


def test_search_after_one_that_waits(qtbot, backend):
    """The one that waits for the account does not replace a newer one."""
    window = MainWindow(backend)
    qtbot.addWidget(window)
    backend.ready.emit(False)
    backend.set_state(authorized=False)
    search(window, "first", scope="library")
    search(window, "second")
    backend.set_state(authorized=True)
    assert [params["term"] for _, params, _ in backend.requests] == ["second"]


@pytest.mark.parametrize("leave", [False, True])
def test_search_before_the_player(qtbot, backend, leave):
    """It is done when the player is ready, unless another list is open."""
    window = MainWindow(backend)
    qtbot.addWidget(window)
    search(window, "term")
    if leave:
        window.go_to_section("queue")
    backend.ready.emit(False)
    backend.set_state(authorized=False)
    assert len(backend.requests) == (not leave)


def test_pictures_of_library_artists(window, backend):
    """They are asked for, since only the catalog has them."""
    window.go_to_section("artists")
    assert backend.requests[-1][1]["include"] == "catalog"
    search(window, "term", "artists", "library")
    assert backend.requests[-1][1]["include[library-artists]"] == "catalog"


@pytest.mark.parametrize("scope", ["catalog", "library"])
@pytest.mark.parametrize("kind", ["songs", "albums"])
def test_search_by_title(window, backend, kind, scope):
    """Songs and albums are not found by the name of their album."""
    search(window, "luna cancion", kind, scope)
    right = make_item(1, title="Canción de la Luna")
    backend.reply([
        make_item(2, title="Other", artist="Luna", album="Canción"),
        make_item(3, title="Luna"), right])
    assert window.model.items == [right]


@pytest.mark.parametrize(("term", "found"), [
    ("radiohead creep", [1]), ("creep radiohead", [1]), ("creep", [1, 2]),
    ("radiohead", [3]), ("the radiohead", []), ("other creep", [2]),
    ("radiohead other", [])])
def test_search_title_and_artist(window, backend, term, found):
    """The artist can be added to the title, but is not enough for albums."""
    search(window, term, "albums")
    items = [
        make_item(1, title="Creep", artist="Radiohead"),
        make_item(2, title="Creep", artist="Other"),
        make_item(3, title="Radiohead", artist="Someone"),
        make_item(4, title="Weather", artist="The Radiohead")]
    backend.reply(items)
    assert window.model.items == [
        items[number - 1] for number in found or range(1, 5)]
    assert window.message.text() == ("" if found else NOTICE)


@pytest.mark.parametrize("term", [
    "Alyssa Reid & oceanfromtheblue", "Alyssa Reid", "oceanfromtheblue",
    "alyssa reid, oceanfromtheblue", "up alyssa"])
@pytest.mark.parametrize("artist", [
    "Alyssa Reid & oceanfromtheblue", "Alyssa Reid, oceanfromtheblue"])
def test_search_songs_by_artist(window, backend, term, artist):
    """The songs are also found by any of their artists."""
    search(window, term)
    right = make_item(1, title="UP", artist=artist)
    backend.reply([right, make_item(2, title="UP", artist="Other")])
    assert window.model.items == [right]


def test_search_artists_is_not_filtered(window, backend):
    """The artists are those that Apple finds, as with other spellings."""
    search(window, "chaikovski", "artists")
    backend.reply([make_item(1, type="artists", title="Tchaikovsky")])
    assert window.model.rowCount() == 1


def test_section_order(window):
    """The sections are in the order that the user expects."""
    labels = [window.sidebar.item(row).text()
              for row in range(window.sidebar.count())]
    assert labels == ["Artists", "Albums", "Songs", "Playlists", "History",
                      "Recently added", "Charts", "Queue", "Saved queues"]
    assert window.sidebar.currentItem().text() == "Recently added"


@pytest.mark.parametrize(
    "section", ["artists", "albums", "songs", "playlists"])
def test_search_in_section(window, backend, section):
    """The search looks for the kind of items of the section."""
    window.go_to_section(section)
    window.search.setText("term")
    window._search()
    assert backend.requests[-1][1]["types"] == section
    name = window.section_labels[section]
    assert window.sidebar.currentItem().text() == name


def test_artist_albums_order(window, backend):
    """All the albums of an artist are shown, the newest first."""
    artist = make_item(1, type="artists", href="/v1/catalog/es/artists/1")
    window.model.set_items([artist])
    window._activate(window.model.index(0))
    backend.reply([
        make_item(2, type="albums", released="1997-05-21"),
        make_item(3, type="albums")], "/v1/catalog/es/artists/1/albums?o=1")
    assert window.model.rowCount() == 0
    assert window.message.text() == "Loading…"
    backend.reply([
        make_item(4, type="albums", released="2016"),
        make_item(5, type="albums", released="2007-10-10")])
    assert [item["id"] for item in window.model.items] == [
        "i.4", "i.5", "i.2", "i.3"]
    assert window.message.text() == ""


def test_album_songs_order(window, backend):
    """The songs of an album are sorted by disc and track."""
    window.model.set_items([make_item(1, type="albums", href="/v1/x/1")])
    window._activate(window.model.index(0))
    backend.reply([
        make_item(1, disc=2, track=1), make_item(2, disc=1, track=10),
        make_item(3, disc=1, track=2)])
    assert [item["id"] for item in window.model.items] == [
        "i.3", "i.2", "i.1"]


@pytest.mark.parametrize(("asked", "answered", "done"), [
    # The last replacement is the one that stays.
    (["1 replace", "2 replace"], "12", ["1 replace", "2 replace"]),
    (["1 replace", "2 replace"], "21", ["2 replace"]),
    (["1 end", "2 following", "3 replace"], "312", ["3 replace"]),
    # One without songs leaves the queue as it was.
    (["1 end", "2 replace: fails"], "21", ["1 end"]),
    (["1 replace: fails", "2 end"], "21", ["2 end"]),
    # Nothing goes before what was asked for earlier.
    (["1 end", "2 end", "3 end"], "312", ["1 end", "2 end", "3 end"]),
    (["1 following", "2 following"], "21", ["1 following", "2 following"]),
    (["1 end: fails", "2 end"], "21", ["2 end"]),
    (["1 replace", "2 end", "3 following"], "321",
     ["1 replace", "2 end", "3 following"]),
    (["1 now", "2 now"], "21", ["1 now", "2 now"]),
    (["1 now", "2 following"], "21", ["1 now", "2 following"]),
    # It does not wait if the queue will be the same.
    (["1 end", "2 following"], "21", ["2 following", "1 end"]),
    (["1 following", "2 now"], "21", ["2 now", "1 following"]),
    (["1 end", "2 now"], "21", ["2 now", "1 end"]),
])
def test_order_of_the_additions(window, backend, asked, answered, done):
    """It is the one of the user, not the one of the answers."""
    backend.commands.clear()
    answers = {}
    for text in asked:
        number, place = text.removesuffix(": fails").split()
        window.adder.add([make_item(
            number, type="albums", href=f"/v1/x/{number}")], place)
        answers[number] = (backend.requests[-1][2], {
            "items": [make_item(number)], "next": ""
        } if text.endswith(place) else {"error": "Timeout"})
    for number in answered:
        callback, reply = answers[number]
        callback(reply)
    assert not window.adder.is_waiting()
    assert backend.commands == [
        ("replace", [f"i.{number}"], [number]) if place == REPLACE
        else ("enqueue", [f"i.{number}"], [number], place)
        for number, place in map(str.split, done)]


def test_song_after_an_album(window, backend):
    """A song waits for the album that was added before, and it is told."""
    backend.commands.clear()
    album = make_item(1, type="albums", href="/v1/x/1")
    window.adder.add([album])
    window.adder.add([make_item(2)])
    assert not backend.commands
    status = window.statusBar()
    assert status.currentMessage() == "Adding “Song 2” to the queue…"
    backend.reply([make_item(3)])
    assert [command[1] for command in backend.commands] == [["i.3"], ["i.2"]]
    assert status.currentMessage() == "Added to the queue: Song 2"
    # A saved queue replaces also what had not arrived.
    window.adder.add([album])
    window.saved_queues.replace_requested.emit([make_item(4)])
    backend.reply([make_item(3)])
    assert backend.commands[2:] == [("replace", ["i.4"], ["4"])]


def item_menu(window, *rows):
    """Return the actions of the menu of some items, by their text."""
    window.list.select_rows([*rows])
    menu = QMenu(window)
    window.fill_item_menu(
        menu, window._chosen_items(window.model.index(rows[-1])))
    return {action.text(): action for action in menu.actions()
            if not action.isSeparator()}


def test_item_menu(window, backend):
    """The menu of an item replaces the queue with it, or adds it."""
    backend.reply([make_item(1)])
    actions = item_menu(window, 0)
    assert list(actions)[:4] == [
        "Play now", "Replace queue", "Add to queue", "Play next"]
    for text, place in (("Play now", NOW), ("Add to queue", AT_END),
                        ("Play next", FOLLOWING)):
        actions[text].trigger()
        assert backend.commands[-1] == ("enqueue", ["i.1"], ["1"], place)
    actions["Replace queue"].trigger()
    assert backend.commands[-1] == ("replace", ["i.1"], ["1"])


def test_several_items(window, backend):
    """All the selected ones are added, in the order of the list."""
    backend.reply([
        make_item(1), make_item(2, type="albums", href="/v1/x/2"),
        make_item(3, playable=False), make_item(4), make_item(5)])
    backend.commands.clear()
    window.list.select_rows([4, 3, 1, 0])
    item_menu(window, 0, 1, 2, 3)["Play now"].trigger()
    status = window.statusBar()
    assert status.currentMessage() == "Adding 3 items to the queue…"
    assert backend.requests[-1][0] == "/v1/x/2/tracks"
    assert not backend.commands
    backend.reply([make_item(21), make_item(22)])
    assert backend.commands == [(
        "enqueue", ["i.1", "i.21", "i.22", "i.4"], ["1", "21", "22", "4"],
        "now")]
    assert status.currentMessage() == "4 songs added to the queue"
    # The menu of an item that is not selected is only for it.
    window.list.select_rows([0, 3])
    assert window._chosen_items(window.model.index(4)) == [
        window.model.items[4]]


def test_add_an_artist_with_thousands_of_albums(window, backend):
    """The user knows that there are more songs."""
    artist = make_item(1, type="artists", href="/v1/catalog/es/artists/1")
    window.adder.add([artist])
    backend.reply([
        make_item(number, type="albums", tracks=[make_item(number)])
        for number in range(300)], f"{artist['href']}/albums?offset=300")
    assert len(backend.commands[-1][1]) == 300
    assert window.statusBar().currentMessage() == (
        "300 songs added to the queue, only from the 300 most popular albums "
        "of each artist")


def test_enter_with_several_songs(qtbot, window, backend):
    """All of them are added, but selecting them does not do anything."""
    backend.reply([make_item(number) for number in range(4)])
    window.show()
    window.list.setFocus()
    backend.commands.clear()
    window.list.select_rows([1, 2])
    qtbot.keyClick(window.list, Qt.Key.Key_Return)
    assert backend.commands == [
        ("enqueue", ["i.1", "i.2"], ["1", "2"], "end")]
    backend.commands.clear()
    for row, key in ((0, Qt.KeyboardModifier.NoModifier),
                     (3, Qt.KeyboardModifier.ControlModifier)):
        qtbot.mouseClick(
            window.list.viewport(), Qt.MouseButton.LeftButton, key,
            window.list.visualRect(window.model.index(row)).center())
    assert window.list.selected_rows() == [0, 3] and not backend.commands


def test_several_songs_without_any_available(window, backend):
    """The user is told why nothing happens."""
    window.adder.add([make_item(number, playable=False) for number in (1, 2)])
    assert window.statusBar().currentMessage() == (
        "These songs are not available in Apple Music.")
    window.adder.add([make_item(number, type="albums", href=f"/v1/x/{number}")
                      for number in (1, 2)])
    for _path, _params, reply in backend.requests[-2:]:
        reply({"items": [], "next": ""})
    assert window.statusBar().currentMessage() == "There are no songs to play."

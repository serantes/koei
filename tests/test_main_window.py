"""Tests of the window, the list and the playback controls."""

import pytest
from conftest import make_item
from PySide6.QtWidgets import QMenu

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
    assert backend.commands[-1] == ("enqueue", ["i.1"], ["1"], False)
    window._activate(window.model.index(2))
    assert backend.commands[-1] == ("enqueue", ["i.3"], ["i.3"], False)
    count = len(backend.commands)
    window._activate(window.model.index(1))
    assert len(backend.commands) == count


def test_open_album_and_go_back(window, backend):
    """An album shows its songs, and Back returns to the list."""
    backend.reply([make_item(
        1, type="library-albums", href="/v1/me/library/albums/l.1?l=es")])
    window._activate(window.model.index(0))
    assert backend.requests[-1][0] == "/v1/me/library/albums/l.1/tracks"
    assert window.back_button.isEnabled()
    window.go_back()
    assert backend.requests[-1][0] == "/v1/me/library/recently-added"
    assert not window.back_button.isEnabled()


def test_search(window, backend):
    """The search uses the chosen scope and type."""
    window.search.setText(" term ")
    window._search()
    path, params, _callback = backend.requests[-1]
    assert path == "/v1/catalog/{storefront}/search"
    assert params["term"] == "term" and params["types"] == "songs"
    window.search_scope.setCurrentIndex(1)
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
    window.go_back()
    window.go_back()
    assert backend.requests[-1][0] == "/v1/me/library/artists"


def choose_type(window, kind):
    """Choose what to search for."""
    window.search_type.setCurrentIndex(window.search_type.findData(kind))


def test_search_types(window, backend):
    """Each type of search asks for its own kind of items."""
    window.search.setText("term")
    for kind, expected in (
            ("songs", "songs"), ("albums", "albums"), ("artists", "artists"),
            ("albumartist", "albums"), ("playlists", "playlists")):
        choose_type(window, kind)
        window._search()
        assert backend.requests[-1][1]["types"] == expected


def test_search_album_artist(window, backend):
    """Only the albums of the artist are shown, also after going back."""
    choose_type(window, "albumartist")
    window.search.setText("rosalia")
    window._search()
    wrong = make_item(1, type="albums", title="Rosalía", artist="Other")
    right = make_item(
        2, type="albums", artist="ROSALÍA & Other", href="/v1/x/albums/2")
    count = len(backend.requests)
    backend.reply([wrong], "/v1/catalog/es/search?offset=25")
    assert len(backend.requests) == count + 1
    backend.reply([wrong, right])
    assert window.model.items == [right]
    window._activate(window.model.index(0))
    window.go_back()
    backend.reply([wrong, right])
    assert window.model.items == [right]


def test_search_without_matches_ends(window, backend):
    """A search that never matches stops asking for more pages."""
    choose_type(window, "albumartist")
    window.search.setText("nobody")
    window._search()
    count = len(backend.requests)
    for _page in range(8):
        backend.reply([make_item(1)], "/v1/catalog/es/search?offset=25")
    assert len(backend.requests) == count + 7
    assert not window.model.canFetchMore()
    assert window.message.text() == "No results."


@pytest.mark.parametrize("scope", [0, 1])
@pytest.mark.parametrize("kind", ["songs", "albums"])
def test_search_by_title(window, backend, kind, scope):
    """Songs and albums are not found by the name of their album."""
    window.search_scope.setCurrentIndex(scope)
    choose_type(window, kind)
    window.search.setText("luna cancion")
    window._search()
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
    kind = "albums"
    choose_type(window, kind)
    window.search.setText(term)
    window._search()
    items = [
        make_item(1, title="Creep", artist="Radiohead"),
        make_item(2, title="Creep", artist="Other"),
        make_item(3, title="Radiohead", artist="Someone"),
        make_item(4, title="Weather", artist="The Radiohead")]
    backend.reply(items)
    assert window.model.items == [items[number - 1] for number in found]


@pytest.mark.parametrize("term", [
    "Alyssa Reid & oceanfromtheblue", "Alyssa Reid", "oceanfromtheblue",
    "alyssa reid, oceanfromtheblue", "up alyssa"])
@pytest.mark.parametrize("artist", [
    "Alyssa Reid & oceanfromtheblue", "Alyssa Reid, oceanfromtheblue"])
def test_search_songs_by_artist(window, backend, term, artist):
    """The songs are also found by any of their artists."""
    choose_type(window, "songs")
    window.search.setText(term)
    window._search()
    right = make_item(1, title="UP", artist=artist)
    backend.reply([right, make_item(2, title="UP", artist="Other")])
    assert window.model.items == [right]


def test_search_artists_is_not_filtered(window, backend):
    """The artists are those that Apple finds, as with other spellings."""
    choose_type(window, "artists")
    window.search.setText("chaikovski")
    window._search()
    backend.reply([make_item(1, type="artists", title="Tchaikovsky")])
    assert window.model.rowCount() == 1


def test_section_order(window):
    """The sections are in the order that the user expects."""
    labels = [window.sidebar.item(row).text()
              for row in range(window.sidebar.count())]
    assert labels == ["Artists", "Albums", "Songs", "Playlists", "History",
                      "Recently added", "Queue", "Saved queues"]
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


def test_item_menu(qtbot, window, backend):
    """The menu of an item replaces the queue with it, or adds it."""
    backend.reply([make_item(1)])
    menu = QMenu()
    qtbot.addWidget(menu)
    window._fill_item_menu(menu, window.model.items[0])
    replace, add, following = menu.actions()
    assert [action.text() for action in menu.actions()] == [
        "Replace queue", "Add to queue", "Play next"]
    replace.trigger()
    assert backend.commands[-1] == ("replace", ["i.1"], ["1"])
    add.trigger()
    assert backend.commands[-1] == ("enqueue", ["i.1"], ["1"], False)
    following.trigger()
    assert backend.commands[-1] == ("enqueue", ["i.1"], ["1"], True)

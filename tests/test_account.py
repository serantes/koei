"""Tests of the favorites, the library and the playlists of the user."""

import pytest
from conftest import make_item
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QInputDialog, QMenu

from koei import account as account_module
from koei.account import Account, Status
from koei.main_window import QUEUE_SECTION, MainWindow
from koei.playlist_dialog import PlaylistDialog

CATALOG = "/v1/catalog/{storefront}"
LIBRARY = "/v1/me/library"

SONG = make_item(1, id="11", type="songs", catalogId="")
OWN_SONG = make_item(2, catalogId="22")
UPLOADED_SONG = make_item(3, catalogId="")
ALBUM = make_item(4, id="44", type="albums", catalogId="",
                  href="/v1/catalog/es/albums/44")
OWN_ALBUM = make_item(5, id="l.5", type="library-albums", catalogId="",
                      href="/v1/me/library/albums/l.5")
ARTIST = make_item(6, id="66", type="artists", catalogId="",
                   href="/v1/catalog/es/artists/66")


@pytest.fixture
def account(backend):
    """Return the account of a user who has signed in, and its messages."""
    account = Account(backend, backend)
    account.messages = []
    account.message.connect(lambda text, _time: account.messages.append(text))
    backend.set_state()
    return account


def status(item, favorite=False, in_library=False):
    """Return an item with what Apple says that it is for the user."""
    return {**item, "favorite": favorite, "inLibrary": in_library}


def accept(backend, **reply):
    """Answer the last change."""
    backend.writes[-1][-1]({"items": [], "next": "", **reply})


@pytest.mark.parametrize(("item", "path", "params"), [
    (SONG, CATALOG, {
        "ids[songs]": "11", "fields[songs]": "inLibrary,personalRating"}),
    (OWN_SONG, LIBRARY, {
        "ids[library-songs]": "i.2",
        "fields[library-songs]": "personalRating"}),
    ({**SONG, "type": "song"}, CATALOG, {
        "ids[songs]": "11", "fields[songs]": "inLibrary,personalRating"}),
    ({**OWN_SONG, "type": "song"}, LIBRARY, {
        "ids[library-songs]": "i.2",
        "fields[library-songs]": "personalRating"}),
    (ARTIST, CATALOG, {
        "ids[artists]": "66",
        "fields[artists]": "inLibrary,personalRating"})])
def test_find(backend, account, item, path, params):
    """Each item is looked for where it is, once at a time."""
    assert account.status(item) == Status()
    for _time in range(2):
        account.find(item)
    (asked, sent, _reply), = backend.requests
    assert asked == path
    assert sent == {**params, "relate": "library", "omit[resource]": "autos"}
    backend.reply([status(item, favorite=True)])
    assert account.status(item) == Status(True, path == LIBRARY)
    # Both versions of a song are the same.
    if item["catalogId"]:
        original = make_item(9, id="22", type="songs", catalogId="")
        assert account.status(original).favorite
    account.find(item)
    backend.reply([status(item)])
    assert not account.status(item).favorite


def test_find_without_an_answer(backend, account):
    """What is not known stays so, and it can be asked for again."""
    for reply in ({"error": "Timeout"}, {"items": [], "next": ""}):
        account.find(SONG)
        backend.requests[-1][2](reply)
        assert account.status(SONG) == Status()
    assert len(backend.requests) == 2 and not account.messages
    account.find(make_item(7, type="stations"))
    assert len(backend.requests) == 2


def test_another_account(backend, account):
    """Nothing is known about it, nor asked for without an account."""
    account.find(SONG)
    backend.reply([status(SONG, True)])
    account.find(SONG)
    backend.set_state(authorized=False)
    backend.reply([status(SONG, True)])
    assert account.status(SONG) == Status()
    account.find(SONG)
    assert len(backend.requests) == 2


def test_set_favorite(monkeypatch, backend, account):
    """It is shown at once, and what was asked for before is ignored."""
    account.find(SONG)
    account.set_favorite([SONG], True)
    assert account.status(SONG).favorite
    method, path, params, content, _reply = backend.writes[-1]
    assert (method, path, content) == ("POST", "/v1/me/favorites", None)
    assert params == {"ids[songs]": "11"}
    backend.reply([status(SONG, False)])
    assert account.status(SONG).favorite
    accept(backend)
    assert account.messages == ["Added to your favorites: Song 1"]
    # For a while, Apple can still tell the previous state.
    account.find(SONG)
    assert len(backend.requests) == 1
    monkeypatch.setattr(account_module, "SETTLE_SECONDS", 0)
    account.find(SONG)
    assert len(backend.requests) == 2
    account.set_favorite([SONG], False)
    assert backend.writes[-1][0] == "DELETE"
    assert account.status(SONG).favorite is False
    accept(backend)
    assert account.messages[-1] == "Removed from your favorites: Song 1"


def test_change_that_fails(backend, account):
    """It is told, and what there is is asked for again."""
    account.set_favorite([SONG], True)
    backend.writes[-1][-1]({"error": "Forbidden", "status": "403"})
    assert account.messages == [
        "Apple Music has not made the change: Forbidden"]
    assert account.status(SONG) == Status()
    backend.reply([status(SONG, False, True)])
    assert account.status(SONG) == Status(False, True)


def test_changes_in_order(backend, account):
    """One waits for the answer to the previous one."""
    account.set_favorite([SONG], True)
    account.set_favorite([SONG], False)
    account.add_to_library([ALBUM])
    assert [write[0] for write in backend.writes] == ["POST"]
    accept(backend)
    assert [write[0] for write in backend.writes] == ["POST", "DELETE"]
    backend.writes[-1][-1]({"error": "Timeout"})
    assert [write[1] for write in backend.writes][-1] == LIBRARY
    accept(backend)
    assert account.status(ALBUM).in_library
    assert account.messages[-1] == "Added to your library: Song 4"


def test_many_items(backend, account):
    """They are changed in groups, whose types can be mixed."""
    account.set_favorite([SONG, ALBUM, OWN_SONG, {**SONG, "id": "12"}], True)
    assert backend.writes[-1][2] == {
        "ids[songs]": "11,12", "ids[albums]": "44",
        "ids[library-songs]": "i.2"}
    accept(backend)
    assert account.messages == ["4 items added to your favorites"]
    songs = [{**SONG, "id": str(number)} for number in range(250)]
    account.add_to_library(songs)
    sizes = []
    for reply in ({}, {"error": "Busy"}, {}):
        sizes.append(len(backend.writes[-1][2]["ids[songs]"].split(",")))
        backend.writes[-1][-1]({"items": [], "next": "", **reply})
    assert sizes == [100, 100, 50]
    assert account.messages[1:] == [
        "Apple Music has not made the change: Busy"]
    assert [account.status(songs[row]).in_library
            for row in (0, 100, 200)] == [True, None, True]


def test_repeated_items(backend, account):
    """Each one is changed once, although the queue has it several times."""
    original = make_item(9, id="22", type="songs", catalogId="")
    account.set_favorite([SONG, OWN_SONG, SONG, original], True)
    (_method, _path, params, _content, _reply), = backend.writes
    assert params == {"ids[songs]": "11,22"}
    accept(backend)
    account.add_to_library([SONG, SONG])
    accept(backend)
    assert account.messages == [
        "2 items added to your favorites", "Added to your library: Song 1"]


PLAYLISTS = [
    {**make_item(number, type="library-playlists", title=title),
     "id": f"p.{number}", "canEdit": can_edit}
    for number, title, can_edit in (
        (1, "Rock", True), (2, "Árbol", True), (3, "Top", False),
        (4, "jazz", True))]


def test_add_to_playlist(backend, account):
    """The songs are added in order, in groups."""
    playlist = PLAYLISTS[0]
    songs = [make_item(number, id=str(number), type="songs")
             for number in range(150)]
    account.add_to_playlist([{**OWN_SONG, "type": "song"}, ALBUM], playlist)
    assert account.messages == ["Adding songs to “Rock”…"]
    backend.reply(songs)
    method, path, params, content, _reply = backend.writes[-1]
    assert (method, path, params) == (
        "POST", "/v1/me/library/playlists/p.1/tracks", {})
    assert len(content["data"]) == 100
    assert content["data"][:2] == [
        {"id": "i.2", "type": "library-songs"}, {"id": "0", "type": "songs"}]
    accept(backend)
    assert len(backend.writes[-1][3]["data"]) == 51
    accept(backend)
    assert len(backend.writes) == 2
    assert account.messages[1:] == ["151 songs added to “Rock”"]
    assert account.last_playlist_id == "p.1"


def test_add_an_artist_with_thousands_of_albums(backend, account):
    """The user knows that there are more songs."""
    account.add_to_playlist([ARTIST], PLAYLISTS[0])
    backend.reply([
        make_item(number, type="albums", tracks=[make_item(number)])
        for number in range(300)], f"{ARTIST['href']}/albums?offset=300")
    for _answer in range(3):
        accept(backend)
    assert account.messages[-1] == (
        "300 songs added to “Rock”, only from the 300 most popular albums of "
        "each artist")


def test_playlist_that_gets_more_songs(backend, account):
    """Those of the second time go after all the previous ones."""
    songs = [make_item(number, id=str(number), type="songs")
             for number in range(250)]
    account.add_to_playlist(songs, PLAYLISTS[0])
    account.set_favorite([SONG], True)
    account.add_to_playlist([ALBUM], PLAYLISTS[0])
    backend.reply([make_item(300, id="300", type="songs")])
    for _answer in range(5):
        accept(backend)
    assert [content and content["data"][0]["id"]
            for _method, _path, _params, content, _reply in backend.writes
            ] == ["0", "100", "200", None, "300"]


def test_new_playlist(backend, account):
    """It is created with its first songs."""
    playlist = {"id": "", "title": "Mine"}
    songs = [make_item(number, id=str(number), type="songs")
             for number in range(120)]
    account.add_to_playlist(songs, playlist)
    method, path, _params, content, _reply = backend.writes[-1]
    assert (method, path) == ("POST", "/v1/me/library/playlists")
    assert content["attributes"] == {"name": "Mine"}
    assert len(content["relationships"]["tracks"]["data"]) == 100
    accept(backend, items=[{**PLAYLISTS[0], "id": "p.9"}])
    assert backend.writes[-1][1].endswith("/p.9/tracks")
    accept(backend)
    assert account.messages[-1] == "120 songs added to “Mine”"
    # Without an answer about the playlist, the others have no place.
    account.add_to_playlist(songs, playlist)
    accept(backend)
    assert account.messages[-1] == (
        "Only the first 100 songs have been added to “Mine”: ?")


def test_playlist_that_fails(backend, account):
    """It is told how much of it has been done."""
    songs = [make_item(number) for number in range(101)]
    for answers, text in (
            (1, "Nothing has been added to “Rock”: Busy"),
            (2, "Only the first 100 songs have been added to “Rock”: Busy")):
        account.add_to_playlist(songs, PLAYLISTS[0])
        for _answer in range(answers - 1):
            accept(backend)
        count = len(backend.writes)
        backend.writes[-1][-1]({"error": "Busy"})
        assert account.messages[-1] == text and len(backend.writes) == count
    # If the songs of an album are not known, nothing is added.
    account.add_to_playlist([SONG, ALBUM], PLAYLISTS[0])
    backend.requests[-1][2]({"error": "Timeout"})
    assert account.messages[-1] == "Nothing has been added to “Rock”: Timeout"
    account.add_to_playlist([{**SONG, "playable": False}], PLAYLISTS[0])
    assert account.messages[-1] == "There are no songs to add."
    assert len(backend.writes) == count


@pytest.fixture
def dialog(qtbot, account):
    """Return the dialog of the playlists, which have not arrived."""
    dialog = PlaylistDialog(account)
    qtbot.addWidget(dialog)
    dialog.show()
    return dialog


def names(dialog):
    """Return the playlists that the dialog shows."""
    return [dialog.list.item(row).text() for row in range(dialog.list.count())]


def test_choose_a_playlist(qtbot, backend, account, dialog):
    """Only those that the user can change are shown, by name."""
    assert dialog.message.text() == "Loading…"
    assert not dialog.ok_button.isEnabled()
    dialog.accept()
    assert dialog.isVisible()
    assert backend.requests[-1][0] == "/v1/me/library/playlists"
    backend.reply(PLAYLISTS[:3], "/v1/me/library/playlists?offset=100")
    backend.reply(PLAYLISTS[3:])
    assert names(dialog) == ["Árbol", "jazz", "Rock"]
    assert dialog.message.isHidden() and dialog.ok_button.isEnabled()
    dialog.field.setText("ÁR")
    assert names(dialog) == ["Árbol"]
    dialog.field.setText("x")
    assert dialog.message.text() == "Nothing matches the filter."
    assert not dialog.ok_button.isEnabled()
    dialog.field.setText("o")
    dialog.list.setCurrentRow(1)
    dialog.field.setText("")
    assert dialog.list.currentItem().text() == "Rock"
    qtbot.keyClick(dialog.field, Qt.Key.Key_Return)
    assert not dialog.isVisible() and dialog.playlist["id"] == "p.1"
    # The next time, the same one is selected.
    account.last_playlist_id = "p.4"
    other = PlaylistDialog(account)
    qtbot.addWidget(other)
    backend.reply(PLAYLISTS)
    assert other.list.currentItem().text() == "jazz"


def test_dialog_without_playlists(monkeypatch, backend, dialog):
    """Another one can be created, and the error can be retried."""
    dialog.field.setText("r")
    assert dialog.message.text() == "Loading…"
    backend.requests[-1][2]({"error": "Timeout"})
    dialog.field.clear()
    assert dialog.message.text() == "Could not load: Timeout"
    assert dialog.retry_button.isVisible()
    dialog.retry_button.click()
    assert dialog.message.text() == "Loading…"
    assert not dialog.retry_button.isVisible()
    backend.reply([PLAYLISTS[2]])
    assert "You do not have any playlist" in dialog.message.text()
    monkeypatch.setattr(QInputDialog, "getText", lambda *_, **__: (" ", True))
    dialog._create()
    assert dialog.isVisible() and dialog.playlist is None
    monkeypatch.setattr(
        QInputDialog, "getText", lambda *_, **__: (" New ", True))
    dialog._create()
    assert not dialog.isVisible()
    assert dialog.playlist == {"id": "", "title": "New"}


@pytest.fixture
def window(qtbot, backend):
    """Return a window whose user has signed in."""
    window = MainWindow(backend)
    qtbot.addWidget(window)
    backend.ready.emit(True)
    backend.set_state()
    backend.requests.clear()
    return window


def menu_of(window, *items):
    """Return the actions about the account of a menu of some items."""
    menu = QMenu(window)
    window.item_menu.fill(menu, [*items])
    return {action.text(): action for action in menu.actions()
            if not action.isSeparator() and "Go to" not in action.text()}


def test_menu_of_an_item(window, backend):
    """What is not known cannot be changed until Apple tells it."""
    actions = menu_of(window, SONG)
    assert [*actions] == [
        "Add to favorites", "Add to library", "Add to playlist…"]
    favorite, library, _playlist = actions.values()
    assert not favorite.isEnabled() and not library.isEnabled()
    backend.reply([status(SONG)])
    assert favorite.isEnabled() and library.isEnabled()
    library.trigger()
    assert backend.writes[-1][:2] == ("POST", LIBRARY)
    assert library.text() == "Already in your library"
    assert not library.isEnabled()
    accept(backend)
    favorite.trigger()
    assert favorite.text() == "Remove from favorites"
    favorite.trigger()
    accept(backend)
    assert [write[0] for write in backend.writes] == [
        "POST", "POST", "DELETE"]


@pytest.mark.parametrize(("items", "texts"), [
    ([OWN_SONG], ["Add to favorites", "Add to playlist…"]),
    ([ARTIST], ["Add to favorites", "Add to playlist…"]),
    ([make_item(7, type="stations")], []),
    ([SONG, OWN_ALBUM], ["Add to favorites", "Remove from favorites",
                         "Add to library", "Add to playlist…"]),
    ([ARTIST, OWN_ALBUM], ["Add to favorites", "Remove from favorites",
                           "Add to playlist…"])])
def test_menu_of_each_type(window, items, texts):
    """Each one has what can be done with it."""
    assert [*menu_of(window, *items)] == texts


def test_menu_of_several_items(window, backend):
    """Only what can be added to the library is."""
    actions = menu_of(window, SONG, OWN_SONG, ALBUM)
    assert not backend.requests
    actions["Add to library"].trigger()
    assert backend.writes[-1][2] == {
        "ids[songs]": "11", "ids[albums]": "44"}
    accept(backend)
    actions["Remove from favorites"].trigger()
    assert backend.writes[-1][0] == "DELETE"


def test_menus_without_account(window, backend):
    """There is nothing to change."""
    backend.set_state(authorized=False)
    assert not menu_of(window, SONG)


def test_selection_menu_that_is_filled_again(window, backend):
    """Its previous actions do not follow the account any longer."""
    window.model.set_items([SONG, OWN_SONG])
    window.list.select_rows([0])
    for _time in range(3):
        window.menus.selection.aboutToShow.emit()
    backend.reply([status(SONG, True)])
    texts = [action.text() for action in window.menus.selection.actions()]
    assert "Remove from favorites" in texts


def test_playlist_of_the_queue(monkeypatch, window, backend):
    """The selected songs of the queue can be kept in one."""
    window.go_to_section(QUEUE_SECTION)
    songs = [make_item(number, type="song") for number in range(3)]
    backend.queue_changed.emit({"position": 0, "items": songs})
    window.list.select_rows([1, 2])
    menu = QMenu(window)
    window.fill_item_menu(menu, songs[1:])
    (action,) = [action for action in menu.actions()
                 if action.text() == "Add to playlist…"]
    monkeypatch.setattr(PlaylistDialog, "exec", lambda dialog: setattr(
        dialog, "playlist", PLAYLISTS[0]))
    action.trigger()
    assert backend.writes[-1][3] == {"data": [
        {"id": "i.1", "type": "library-songs"},
        {"id": "i.2", "type": "library-songs"}]}
    accept(backend)
    assert window.statusBar().currentMessage() == "2 songs added to “Rock”"
    monkeypatch.setattr(PlaylistDialog, "exec", lambda dialog: 0)
    count = len(backend.writes)
    action.trigger()
    assert len(backend.writes) == count


def test_star_of_the_song(window, backend):
    """It follows the song, and the menus."""
    window.show()
    stars = [controls.favorite_button
             for controls in (window.player, window.panel.controls)]
    assert all(star.isHidden() for star in stars)
    song = {**SONG, "type": "song"}
    backend.set_state(playback=2, item=song)
    assert len(backend.requests) == 1 and all(
        star.isHidden() for star in stars)
    backend.reply([status(SONG, True)])
    assert all(star.isChecked() and not star.isHidden() for star in stars)
    assert stars[0].toolTip() == "Remove from favorites"
    # The states that do not change the song do not ask for it again.
    backend.set_state(playback=2, item=song, position=3)
    assert len(backend.requests) == 1
    stars[1].click()
    assert backend.writes[-1][0] == "DELETE"
    assert not any(star.isChecked() for star in stars)
    accept(backend)
    menu_of(window, SONG)["Add to favorites"].trigger()
    assert all(star.isChecked() for star in stars)
    backend.set_state(playback=2, item={**OWN_SONG, "type": "song"})
    assert all(star.isHidden() for star in stars)
    backend.set_state(authorized=False, playback=2, item=song)
    assert all(star.isHidden() for star in stars)
    count = len(backend.requests)
    backend.set_state(playback=2, item=song)
    assert backend.requests[count][0] == CATALOG

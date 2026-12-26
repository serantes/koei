"""Main window: search, library, queue and playback controls."""

from urllib.parse import urlsplit

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QSplitter,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .artwork import ArtworkLoader
from .constants import (
    APP_NAME,
    APP_TITLE,
    ARTIST_TYPES,
    PLAYING_SONG_TYPE,
    SONG_TYPES,
    STATE_PLAYING,
)
from .history import History
from .i18n import i18n
from .menus import Menus
from .model import ItemModel
from .player_bar import PlayerBar
from .utils import matches
from .widgets import ItemDelegate, SearchBox

DEFAULT_VOLUME = 80
PAGE_LIMIT = 100
SEARCH_LIMIT = 25
RECENT_LIMIT = 25
QUEUE_BEFORE = 50
QUEUE_AFTER = 150

QUEUE_SECTION = "queue"
SEARCH_SECTION = "search"
HISTORY_SECTION = "history"
ALBUM_ARTIST = "albumartist"

# Field that must have the words of the search. The API looks for them in all
# the fields, so the other results are discarded.
SEARCH_FIELDS = {
    "songs": "title",
    "albums": "title",
    ALBUM_ARTIST: "artist",
}


def library_sections():
    """Return the label, API path and parameters of each library section."""
    page = {"limit": PAGE_LIMIT}
    return {
        "recent": (i18n("Recently added"), "/v1/me/library/recently-added",
                   {"limit": RECENT_LIMIT}),
        "songs": (i18n("Songs"), "/v1/me/library/songs", page),
        "albums": (i18n("Albums"), "/v1/me/library/albums", page),
        "artists": (i18n("Artists"), "/v1/me/library/artists", page),
        "playlists": (i18n("Playlists"), "/v1/me/library/playlists", page),
    }


class MainWindow(QMainWindow):
    """Main window: search, library, queue and playback controls."""

    def __init__(self, backend):
        super().__init__()
        self.backend = backend
        self.settings = QSettings(APP_NAME, APP_NAME)
        self.played = History(
            self.settings, "played",
            lambda song: song["catalogId"] or song["id"], self)
        self.searches = History(self.settings, "searches", str.casefold, self)
        self.last_played = ""
        self.artwork = ArtworkLoader(self)
        self.sections = library_sections()
        self.section_labels = {
            **{name: label for name, (label, _path, _params)
               in self.sections.items()},
            QUEUE_SECTION: i18n("Queue"),
            HISTORY_SECTION: i18n("History"),
        }
        self.queue = {"position": -1, "items": []}
        self.section = "recent"
        self.back_stack = []
        self.location = None
        self.is_ready = False
        self.authorized = None
        self.signing_in = False
        self.setWindowTitle(APP_TITLE)
        self.resize(1000, 700)

        self.back_button = QToolButton()
        self.back_button.setIcon(QIcon.fromTheme(
            "go-previous", self.style().standardIcon(
                QStyle.StandardPixmap.SP_ArrowBack)))
        self.back_button.setToolTip(i18n("Back"))
        self.back_button.setEnabled(False)
        self.back_button.clicked.connect(self.go_back)
        self.search_box = SearchBox()
        self.search = self.search_box.lineEdit()
        self.search.setPlaceholderText(i18n("Search"))
        self.search.setClearButtonEnabled(True)
        self.search.submitted.connect(self._search)
        self.search_box.activated.connect(self._search)
        self.clear_searches_button = self._clear_button(
            i18n("Clear the search history"), self.searches)
        self.search_scope = QComboBox()
        self.search_scope.addItem("Apple Music", "catalog")
        self.search_scope.addItem(i18n("My library"), "library")
        self.search_type = QComboBox()
        self.search_type.addItem(i18n("Songs"), "songs")
        self.search_type.addItem(i18n("Albums"), "albums")
        self.search_type.addItem(i18n("Artists"), "artists")
        self.search_type.addItem(i18n("Album artist"), ALBUM_ARTIST)
        self.search_type.addItem(i18n("Playlists"), "playlists")
        for combo in (self.search_scope, self.search_type):
            combo.activated.connect(self._search)
        web_button = QPushButton(i18n("Apple website"))
        web_button.setToolTip(
            i18n("Show the web player, for example to sign out"))
        web_button.clicked.connect(self.show_web)

        self.sidebar = QListWidget()
        for name, label in self.section_labels.items():
            self._add_section(name, label)
        self.sidebar.setCurrentRow(0)
        self.sidebar.itemClicked.connect(
            lambda item: self._open_section(
                item.data(Qt.ItemDataRole.UserRole)))

        self.heading = QLabel()
        font = self.heading.font()
        font.setPointSize(font.pointSize() + 4)
        font.setBold(True)
        self.heading.setFont(font)
        self.heading.setTextFormat(Qt.TextFormat.PlainText)
        self.clear_played_button = self._clear_button(
            i18n("Clear the history of played songs"), self.played)
        self.clear_played_button.hide()
        self.message = QLabel(i18n("Connecting to Apple Music…"))
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setWordWrap(True)
        self.model = ItemModel(backend, self)
        self.model.status_changed.connect(self._show_message)
        self.delegate = ItemDelegate(self.artwork, self)
        self.list = QListView()
        self.list.setModel(self.model)
        self.list.setItemDelegate(self.delegate)
        self.list.setUniformItemSizes(True)
        self.list.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.list.activated.connect(self._activate)
        self.artwork.loaded.connect(
            lambda _url: self.list.viewport().update())

        self.notice = QWidget()
        notice_layout = QHBoxLayout(self.notice)
        notice_layout.addWidget(QLabel(
            i18n("Not signed in: only previews of the songs are played.")), 1)
        sign_in_button = QPushButton(i18n("Sign in"))
        sign_in_button.clicked.connect(self._sign_in)
        notice_layout.addWidget(sign_in_button)
        self.notice.hide()

        top = QHBoxLayout()
        top.addWidget(self.back_button)
        top.addWidget(self.search_box, 1)
        top.addWidget(self.clear_searches_button)
        top.addWidget(self.search_scope)
        top.addWidget(self.search_type)
        top.addWidget(web_button)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        heading_layout = QHBoxLayout()
        heading_layout.addWidget(self.heading, 1)
        heading_layout.addWidget(self.clear_played_button)
        content_layout.addLayout(heading_layout)
        content_layout.addWidget(self.message)
        content_layout.addWidget(self.list, 1)
        splitter = QSplitter()
        splitter.addWidget(self.sidebar)
        splitter.addWidget(content)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([200, 800])
        self.player = PlayerBar(
            backend, self.artwork,
            self.settings.value("volume", DEFAULT_VOLUME, int))

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addLayout(top)
        layout.addWidget(self.notice)
        layout.addWidget(splitter, 1)
        layout.addWidget(self.player)
        self.setCentralWidget(central)

        self.menus = Menus(self)
        self.search_box.set_terms(self.searches.items)
        self.searches.changed.connect(
            lambda: self.search_box.set_terms(self.searches.items))
        self.played.changed.connect(self._on_played_changed)

        backend.ready.connect(self._on_ready)
        backend.state_changed.connect(self._on_state)
        backend.queue_changed.connect(self._on_queue)
        backend.support_checked.connect(self._on_support)
        backend.failed.connect(
            lambda text: self.statusBar().showMessage(
                i18n("Error: %1", text), 8000))

        geometry = self.settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)

    def closeEvent(self, event):
        """Save the settings and quit, even if the web window is open."""
        self.settings.setValue("volume", self.player.volume.value())
        self.settings.setValue("geometry", self.saveGeometry())
        super().closeEvent(event)
        QApplication.quit()

    def show_web(self):
        """Show the window of the web player."""
        self.backend.view.show()
        self.backend.view.raise_()
        self.backend.view.activateWindow()

    def focus_search(self):
        """Move to the search field, ready to write another term."""
        self.search_box.setFocus()
        self.search.selectAll()

    def go_to_section(self, name):
        """Open a section and select it in the sidebar."""
        self.sidebar.setCurrentRow(list(self.section_labels).index(name))
        self._open_section(name)

    def go_back(self):
        """Return to the list from which the current one was opened."""
        if self.back_stack:
            self._open(*self.back_stack.pop())
        self._update_back()

    def _update_back(self):
        self.back_button.setEnabled(bool(self.back_stack))
        self.menus.back.setEnabled(bool(self.back_stack))

    def _clear_button(self, tooltip, history):
        button = QToolButton()
        icon = QIcon.fromTheme("edit-clear-history")
        if icon.isNull():
            icon = self.style().standardIcon(
                QStyle.StandardPixmap.SP_TrashIcon)
        button.setIcon(icon)
        button.setToolTip(tooltip)
        button.setEnabled(bool(history.items))
        button.clicked.connect(history.clear)
        history.changed.connect(
            lambda: button.setEnabled(bool(history.items)))
        return button

    def _add_section(self, name, label):
        item = QListWidgetItem(label)
        item.setData(Qt.ItemDataRole.UserRole, name)
        self.sidebar.addItem(item)

    def _show_message(self, text):
        self.message.setText(text)
        self.message.setVisible(bool(text))

    def _sign_in(self):
        self.signing_in = True
        self.show_web()

    def _on_ready(self, _authorized):
        self.is_ready = True
        self.authorized = None
        self.backend.command("volume", self.player.volume.value() / 100)

    def _on_state(self, state):
        if state["authorized"] != self.authorized:
            self.authorized = state["authorized"]
            self.notice.setVisible(not self.authorized)
            if self.authorized and self.signing_in:
                self.signing_in = False
                self.backend.view.hide()
            if self.section in self.sections:
                self._open_section(self.section)
        item = state["item"]
        current_id = item["id"] if item else ""
        if current_id != self.last_played and (
                not item or state["playback"] == STATE_PLAYING):
            self.last_played = current_id
            if item and item["type"] in (PLAYING_SONG_TYPE, *SONG_TYPES):
                # With the type of the lists, so it can be played from them.
                self.played.add({**item, "type": SONG_TYPES[0]})
        if current_id != self.delegate.current_id:
            self.delegate.current_id = current_id
            self.list.viewport().update()
            self.setWindowTitle(
                f"{item['title']} - {item['artist']}" if item else APP_TITLE)

    def _on_queue(self, queue):
        self.queue = queue
        if self.section == QUEUE_SECTION:
            self._show_queue()

    def _on_played_changed(self):
        if self.section == HISTORY_SECTION:
            position = self.list.verticalScrollBar().value()
            self._show_history()
            self.list.verticalScrollBar().setValue(position)

    def _on_support(self, support):
        labels = {
            "widevine": i18n("the Widevine DRM module (see --widevine-path)"),
            "aac": i18n("the AAC codec in QtWebEngine"),
        }
        missing = [label for name, label in labels.items()
                   if not support[name]]
        if missing:
            self.statusBar().showMessage(
                i18n("Playback needs: %1", ", ".join(missing)))

    def _open_section(self, name):
        self.section = name
        self.clear_played_button.setVisible(name == HISTORY_SECTION)
        self.back_stack.clear()
        self._update_back()
        if name == HISTORY_SECTION:
            self._show_history()
            return
        if name == QUEUE_SECTION:
            self._show_queue()
            self.list.scrollTo(self.model.index(self.queue["position"]))
            return
        label, path, params = self.sections[name]
        if self.authorized:
            self._open(label, path, params)
            return
        self.location = None
        self.heading.setText(label)
        self.model.set_items([])
        self._show_message(
            i18n("Sign in to see your library.") if self.is_ready
            else i18n("Connecting to Apple Music…"))

    def _show_queue(self):
        self.location = None
        self.heading.setText(self.section_labels[QUEUE_SECTION])
        self.model.set_items(
            self.queue["items"], i18n("The queue is empty."))

    def _show_history(self):
        self.location = None
        self.heading.setText(self.section_labels[HISTORY_SECTION])
        self.model.set_items(
            list(self.played.items), i18n("You have not played any song yet."))

    def _open(self, title, path, params, accept=None):
        self.location = (title, path, params, accept)
        self.heading.setText(title)
        self.model.load(path, params, accept)

    def _search(self):
        term = self.search.text().strip()
        if not term or not self.is_ready:
            return
        self.searches.add(term)
        kind = self.search_type.currentData()
        field = SEARCH_FIELDS.get(kind)
        accept = field and (lambda item: matches(term, item[field]))
        if kind == ALBUM_ARTIST:
            kind = "albums"
        if self.search_scope.currentData() == "library":
            path, kind = "/v1/me/library/search", f"library-{kind}"
        else:
            path = "/v1/catalog/{storefront}/search"
        self.section = SEARCH_SECTION
        self.clear_played_button.hide()
        self.sidebar.clearSelection()
        self.back_stack.clear()
        self._update_back()
        self._open(i18n("Results for “%1”", term), path,
                   {"term": term, "types": kind, "limit": SEARCH_LIMIT},
                   accept)

    def _activate(self, index):
        if self.section == QUEUE_SECTION:
            self.backend.command("jump", index.row())
            return
        item = self.model.items[index.row()]
        if item["type"] in SONG_TYPES:
            self._play_from(index.row())
        elif item["href"]:
            if self.location:
                self.back_stack.append(self.location)
            self._update_back()
            path = urlsplit(item["href"]).path
            content = "albums" if item["type"] in ARTIST_TYPES else "tracks"
            self._open(
                item["title"], f"{path}/{content}", {"limit": PAGE_LIMIT})

    def _play_from(self, row):
        """Play a song and queue the ones around it in the list."""
        chosen = self.model.items[row]
        if not chosen["playable"]:
            self.statusBar().showMessage(
                i18n("This song is not available in Apple Music."), 5000)
            return
        before = [item for item in self.model.items[:row]
                  if item["type"] in SONG_TYPES and item["playable"]]
        after = [item for item in self.model.items[row:]
                 if item["type"] in SONG_TYPES and item["playable"]]
        before = before[-QUEUE_BEFORE:]
        songs = before + after[:QUEUE_AFTER]
        self.backend.command(
            "playSongs", [song["id"] for song in songs],
            [song["catalogId"] or song["id"] for song in songs], len(before))

"""Main window: search, library, queue and playback controls."""

import re
from functools import partial

from PySide6.QtCore import QEvent, QSettings, Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QPushButton,
    QSplitter,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .album_years import AlbumYears
from .artwork import ArtworkLoader
from .constants import (
    APP_TITLE,
    ARTIST_TYPES,
    ORGANIZATION,
    PLAYING_SONG_TYPE,
    SETTINGS_NAME,
    SONG_TYPES,
    STATE_PLAYING,
)
from .discs import learn_discs
from .fetch import (
    PAGE_LIMIT,
    collect_songs,
    content_order,
    content_path,
)
from .filter_bar import FilterBar, matches_item
from .history import History
from .i18n import i18nc, i18ncp
from .menus import Menus
from .model import ItemModel
from .player_bar import PlayerBar
from .queue_editor import (
    AT_END,
    FOLLOWING,
    REPLACE,
    QueueEditor,
    enqueue_options,
)
from .saved_queues_page import SavedQueuesPage
from .session import Session
from .song_lyrics import SongLyrics
from .song_panel import SongPanel
from .tray import TrayIcon
from .utils import format_time, matches_artist, matches_song, matches_title
from .widgets import ItemDelegate, ItemList, SearchBox

DEFAULT_VOLUME = 80
SEARCH_LIMIT = 25
RECENT_LIMIT = 25
# Results of a search after which a filter does not ask for more by itself.
MAX_FILTERED_RESULTS = 500

QUEUE_SECTION = "queue"
SAVED_SECTION = "saved"
SEARCH_SECTION = "search"
RECENT_SECTION = "recent"
HISTORY_SECTION = "history"
ALBUM_ARTIST = "albumartist"

# Whether a result is what the search asks for. The API looks for the words in
# all the fields, so the other results are discarded.
SEARCH_FILTERS = {
    "songs": matches_song,
    "albums": matches_title,
    ALBUM_ARTIST: matches_artist,
}


def library_sections():
    """Return the label, API path and parameters of each library section."""
    page = {"limit": PAGE_LIMIT}
    return {
        "artists": (
            i18nc("@title section", "Artists"),
            "/v1/me/library/artists",
            page,
        ),
        "albums": (
            i18nc("@title section", "Albums"),
            "/v1/me/library/albums",
            page,
        ),
        "songs": (
            i18nc("@title section", "Songs"),
            "/v1/me/library/songs",
            page,
        ),
        "playlists": (
            i18nc("@title section", "Playlists"),
            "/v1/me/library/playlists",
            page,
        ),
        RECENT_SECTION: (
            i18nc("@title section", "Recently added"),
            "/v1/me/library/recently-added",
            {"limit": RECENT_LIMIT},
        ),
    }


class MainWindow(QMainWindow):
    """Main window: search, library, queue and playback controls."""

    def __init__(self, backend):
        super().__init__()
        self.backend = backend
        self.settings = QSettings(ORGANIZATION, SETTINGS_NAME)
        self.played = History(
            self.settings, "played",
            lambda song: song["catalogId"] or song["id"], self)
        self.searches = History(self.settings, "searches", str.casefold, self)
        self.last_played = ""
        self.artwork = ArtworkLoader(self)
        self.sections = library_sections()
        labels = {name: label for name, (label, _path, _params)
                  in self.sections.items()}
        recent = labels.pop(RECENT_SECTION)
        # In the order of the sidebar.
        self.section_labels = {
            **labels,
            HISTORY_SECTION: i18nc("@title section", "History"),
            RECENT_SECTION: recent,
            QUEUE_SECTION: i18nc("@title section", "Queue"),
            SAVED_SECTION: i18nc("@title section", "Saved queues"),
        }
        self.queue = {"position": -1, "items": []}
        self.section = RECENT_SECTION
        self.back_stack = []
        self.location = None
        self.is_ready = False
        self.authorized = None
        self.signing_in = False
        self.quitting = False
        self.setWindowTitle(APP_TITLE)
        self.resize(1200, 760)

        self.back_button = QToolButton()
        self.back_button.setIcon(QIcon.fromTheme(
            "go-previous", self.style().standardIcon(
                QStyle.StandardPixmap.SP_ArrowBack)))
        self.back_button.setToolTip(i18nc("@info:tooltip", "Back"))
        self.back_button.setEnabled(False)
        self.back_button.clicked.connect(self.go_back)
        self.search_box = SearchBox()
        self.search = self.search_box.lineEdit()
        self.search.setPlaceholderText(i18nc("@info:placeholder", "Search"))
        self.search.setClearButtonEnabled(True)
        self.search.submitted.connect(self._search)
        self.search_box.activated.connect(self._search)
        self.clear_searches_button = self._clear_button(
            i18nc("@info:tooltip", "Clear the search history"), self.searches)
        self.search_scope = QComboBox()
        self.search_scope.addItem("Apple Music", "catalog")
        self.search_scope.addItem(
            i18nc("@item:inlistbox", "My library"), "library"
        )
        self.search_type = QComboBox()
        self.search_type.addItem(
            i18nc("@item:inlistbox", "Artists"), "artists"
        )
        self.search_type.addItem(
            i18nc("@item:inlistbox", "Album artist"), ALBUM_ARTIST
        )
        self.search_type.addItem(i18nc("@item:inlistbox", "Albums"), "albums")
        self.search_type.addItem(i18nc("@item:inlistbox", "Songs"), "songs")
        self.search_type.addItem(
            i18nc("@item:inlistbox", "Playlists"), "playlists"
        )
        self._choose_search_type("songs")
        for combo in (self.search_scope, self.search_type):
            combo.activated.connect(self._search)
        web_button = QPushButton(i18nc("@action:button", "Apple website"))
        web_button.setToolTip(
            i18nc(
                "@info:tooltip", "Show the web player, for example to sign out"
            )
        )
        web_button.clicked.connect(self.show_web)

        self.sidebar = QListWidget()
        for name, label in self.section_labels.items():
            self._add_section(name, label)
        self._select_section(self.section)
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
            i18nc("@info:tooltip", "Clear the history of played songs"),
            self.played,
        )
        self.clear_played_button.hide()
        self.queue_summary = QLabel()
        self.queue_summary.setTextFormat(Qt.TextFormat.PlainText)
        self.queue_summary.hide()
        self.message = QLabel(i18nc("@info", "Connecting to Apple Music…"))
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setWordWrap(True)
        self.model = ItemModel(backend, self)
        self.model.status_changed.connect(self._on_model_status)
        self.delegate = ItemDelegate(self.artwork, self)
        self.album_years = AlbumYears(backend, self)
        self.album_years.changed.connect(
            lambda: self.list.viewport().update())
        self.list = ItemList()
        self.list.setModel(self.model)
        self.list.setItemDelegate(self.delegate)
        self.list.activated.connect(self._activate)
        self.list.customContextMenuRequested.connect(self._show_item_menu)
        self.queue_editor = QueueEditor(backend, self.list, self)
        self.filter_bar = FilterBar(self.settings)
        self.filter_bar.changed.connect(self._apply_filter)
        self.is_filter_valid = True
        self.status_text = self.message.text()
        self.saved_queues = SavedQueuesPage()
        self.saved_queues.hide()
        self.saved_queues.opened.connect(self._show_saved_songs)
        self.saved_queues.replace_requested.connect(
            lambda songs: self._send_songs("replace", songs))
        self.saved_queues.add_requested.connect(self._add_saved_songs)
        self.saved_queues.message.connect(
            lambda text: self.statusBar().showMessage(text, 5000))
        self.saved_queues.model.changed.connect(self._show_saved_message)
        self.saved_queues.hidden_selected.connect(self.filter_bar.field.clear)
        self.save_queue_button = QToolButton()
        self.save_queue_button.setDefaultAction(self.saved_queues.save_action)
        self.save_queue_button.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.save_queue_button.hide()
        self.artwork.loaded.connect(
            lambda _url: self.list.viewport().update())

        self.notice = QWidget()
        notice_layout = QHBoxLayout(self.notice)
        notice_layout.addWidget(
            QLabel(
                i18nc(
                    "@info",
                    "Not signed in: only previews of the songs are played.",
                )
            ),
            1,
        )
        sign_in_button = QPushButton(i18nc("@action:button", "Sign in"))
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
        heading_layout.addWidget(self.queue_summary)
        heading_layout.addWidget(self.save_queue_button)
        content_layout.addLayout(heading_layout)
        content_layout.addWidget(self.message)
        content_layout.addWidget(self.list, 1)
        content_layout.addWidget(self.saved_queues, 1)
        content_layout.addWidget(self.filter_bar)
        volume = self.settings.value("volume", DEFAULT_VOLUME, int)
        self.lyrics = SongLyrics(backend, self.settings, self)
        self.panel = SongPanel(backend, self.artwork, volume, self.lyrics)
        self.splitter = splitter = QSplitter()
        splitter.addWidget(self.sidebar)
        splitter.addWidget(content)
        splitter.addWidget(self.panel)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([180, 660, 360])
        splitter.setCollapsible(2, False)
        self.player = PlayerBar(backend, self.artwork, volume)
        for controls in (self.player, self.panel.controls):
            controls.panel_toggled.connect(self.show_panel)
        self.panel.tabs.currentChanged.connect(self._show_bar)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addLayout(top)
        layout.addWidget(self.notice)
        layout.addWidget(splitter, 1)
        layout.addWidget(self.player)
        self.setCentralWidget(central)

        self.menus = Menus(self)
        self.tray = TrayIcon(self)
        self.search_box.set_terms(self.searches.items)
        self.searches.changed.connect(
            lambda: self.search_box.set_terms(self.searches.items))
        self.played.changed.connect(self._on_played_changed)

        backend.ready.connect(self._on_ready)
        self.session = Session(backend, self.settings, self)
        backend.state_changed.connect(self._on_state)
        backend.queue_changed.connect(self._on_queue)
        backend.support_checked.connect(self._on_support)
        backend.failed.connect(self._on_failed)

        sizes = self.settings.value("splitter")
        if sizes:
            splitter.restoreState(sizes)
        self.show_panel(self.settings.value("panel", True, bool))
        geometry = self.settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)
        if self.session.restoring:
            self.go_to_section(QUEUE_SECTION)

    def closeEvent(self, event):
        """Quit, even if the web window is open, or hide in the tray."""
        self._save()
        # Qt also closes the window when the program has to end.
        if (self.tray.close_to_tray and self.tray.can_hide()
                and event.spontaneous() and not self.quitting):
            event.ignore()
            self.hide()
            return
        super().closeEvent(event)
        QApplication.quit()

    def changeEvent(self, event):
        """Move the window to the tray when it is minimized.

        Wayland does not report it, so there KWinWatcher does it.
        """
        super().changeEvent(event)
        if (event.type() == QEvent.Type.WindowStateChange
                and self.isMinimized()):
            # Qt is still changing the state.
            QTimer.singleShot(0, self, self.hide_in_tray)

    def showEvent(self, event):
        """Update the menu of the tray."""
        super().showEvent(event)
        self.tray.update_window()
        if self.section == QUEUE_SECTION:
            # Once the window has its size.
            QTimer.singleShot(
                0, self, lambda: self.section == QUEUE_SECTION
                and self.list.show_row(self.queue["position"]))

    def hideEvent(self, event):
        """Update the menu of the tray."""
        super().hideEvent(event)
        self.tray.update_window()

    def quit(self):
        """Close the window and the program, whatever the settings say."""
        self.quitting = True
        self.close()

    def hide_in_tray(self):
        """Hide the window, if it can be opened again from the tray."""
        # A hidden window would leave its open dialog alone.
        if self.tray.can_hide() and not QApplication.activeModalWidget():
            self._save()
            self.hide()

    def show_window(self):
        """Show the window in front of the others."""
        self.setWindowState(
            self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def _save(self):
        self.settings.setValue("volume", self.player.volume.value())
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("splitter", self.splitter.saveState())
        self.session.save()

    def show_panel(self, visible):
        """Show or hide the panel of the song."""
        self.settings.setValue("panel", visible)
        self.panel.setVisible(visible)
        self._show_bar()
        self.lyrics.set_active(visible)
        self.menus.panel.setChecked(visible)
        for controls in (self.player, self.panel.controls):
            controls.panel_button.setChecked(visible)

    def _show_bar(self, _tab=0):
        """Show the bar, unless the panel already has the controls."""
        self.player.setVisible(
            self.panel.isHidden() or self.panel.shows_lyrics())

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
        self._select_section(name)
        self._open_section(name)

    def go_back(self):
        """Return to the list from which the current one was opened."""
        if self.back_stack:
            self.back_stack.pop()()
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

    def _select_section(self, name):
        self.sidebar.setCurrentRow(list(self.section_labels).index(name))

    def _choose_search_type(self, kind):
        self.search_type.setCurrentIndex(self.search_type.findData(kind))

    def _add_section(self, name, label):
        item = QListWidgetItem(label)
        item.setData(Qt.ItemDataRole.UserRole, name)
        self.sidebar.addItem(item)

    def _show_message(self, text):
        self.status_text = text
        self._update_message()

    def _update_message(self):
        """Show what is known about the list, or else about its filter."""
        text = self.status_text or self._filter_text()
        self.message.setText(text)
        self.message.setVisible(bool(text))

    def _filter_text(self):
        """Return why the filter shows nothing, or "" if it does."""
        if not self.is_filter_valid:
            return i18nc("@info", "The regular expression is not valid.")
        in_tree = not self.saved_queues.isHidden()
        if not self.list.accept or not (
                self.saved_queues.tree.is_empty() if in_tree
                else not self.list.visible_rows()):
            return ""
        if self.model.loading and not in_tree:
            return i18nc("@info:status", "Loading…")
        return i18nc("@info", "Nothing matches the filter.")

    def _apply_filter(self):
        """Show only what passes the filter in the list or in the tree."""
        try:
            find = self.filter_bar.text_filter()
            self.is_filter_valid = True
        except re.error:
            find = None
            self.is_filter_valid = False
        self.list.set_filter(find and partial(matches_item, find))
        # Its actions are also used from the other sections.
        self.saved_queues.tree.set_filter(
            None if self.saved_queues.isHidden() else find)
        self._load_filtered()
        self._update_message()

    def _on_model_status(self, text):
        self._load_filtered()
        self._show_message(text)

    def _load_filtered(self):
        """Ask for more items if those that pass the filter are few.

        The list only does it when its last row is seen, and it may be hidden.
        """
        if (self.list.accept and self.model.canFetchMore()
                and not (self.section == SEARCH_SECTION
                         and len(self.model.items) >= MAX_FILTERED_RESULTS)
                and self.list.is_at_end()):
            self.model.fetchMore()

    def _push_back(self, function):
        """Make Back call a function and filter again as now.

        The filter is removed, because what is opened is another list.
        """
        text = self.filter_bar.field.text()

        def go_back():
            function()
            self.filter_bar.field.setText(text)

        self.back_stack.append(go_back)
        self.filter_bar.field.clear()
        self._update_back()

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
            self._mark_current()
            self.setWindowTitle(
                f"{item['title']} - {item['artist']}" if item else APP_TITLE)

    def _on_queue(self, queue):
        previous, self.queue = self.queue, queue
        self.saved_queues.set_queue(queue["items"])
        learn_discs(queue["items"])
        self.album_years.find(queue["items"])
        self._show_summary()
        if self.section == QUEUE_SECTION:
            # The user may be looking at other songs, or have moved some; then
            # the list only goes to the current one when it changes.
            follow = self._is_another_song(previous, queue) or (
                self.list.is_row_visible(previous["position"])
                and not self.queue_editor.pending_rows)
            if queue["items"] != self.model.items:
                position = self.list.verticalScrollBar().value()
                selected = self.queue_editor.selected_ids()
                self._show_queue()
                self.list.verticalScrollBar().setValue(position)
                self.queue_editor.restore_selection(selected)
            self._mark_current()
            if previous["position"] < 0 <= queue["position"]:
                # A restored queue gets its songs before its position.
                self.queue_editor.restore_selection()
            if follow:
                self.list.show_row(queue["position"])

    @staticmethod
    def _is_another_song(previous, queue):
        """Return whether the current song of two queues is not the same."""
        def current(queue):
            position, items = queue["position"], queue["items"]
            return (items[position]["id"] if 0 <= position < len(items)
                    else None)

        # The queue may have a song several times.
        return current(previous) != current(queue) or (
            previous["items"] == queue["items"]
            and previous["position"] != queue["position"])

    def _on_failed(self, error):
        self.statusBar().showMessage(
            i18nc("@info:status", "Error: %1", error), 8000)
        if self.section == QUEUE_SECTION and not self.queue["items"]:
            # Perhaps the queue could not be restored.
            self._show_queue()

    def _mark_current(self):
        """Highlight the song that is being played."""
        self.delegate.current_row = None
        if self.section == QUEUE_SECTION:
            self.delegate.current_row = (
                self.queue["position"] if self.delegate.current_id else -1)
        self.list.viewport().update()

    def _on_played_changed(self):
        if self.section == HISTORY_SECTION:
            position = self.list.verticalScrollBar().value()
            self._show_history()
            self.list.verticalScrollBar().setValue(position)

    def _on_support(self, support):
        labels = {
            "widevine": i18nc(
                "@item missing component",
                "the Widevine DRM module (see --widevine-path)",
            ),
            "aac": i18nc(
                "@item missing component", "the AAC codec in QtWebEngine"
            ),
        }
        missing = [label for name, label in labels.items()
                   if not support[name]]
        if missing:
            self.statusBar().showMessage(
                i18nc("@info:status", "Playback needs: %1", ", ".join(missing))
            )

    def _set_section(self, name):
        self.filter_bar.field.clear()
        self.section = name
        self.clear_played_button.setVisible(name == HISTORY_SECTION)
        in_queue = name == QUEUE_SECTION
        self.save_queue_button.setVisible(in_queue)
        self._show_tree(name == SAVED_SECTION)
        self.delegate.album_years = self.album_years if in_queue else None
        self.list.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection if in_queue
            else QAbstractItemView.SelectionMode.SingleSelection)
        self._mark_current()
        self.queue_editor.set_active(in_queue)
        self._show_summary()

    def _show_summary(self):
        """Show how many songs the queue has and how long they are."""
        items = self.queue["items"]
        self.queue_summary.setVisible(
            self.section == QUEUE_SECTION and bool(items))
        self.queue_summary.setText(
            i18ncp(
                "@info",
                "%1 song · Duration: %2",
                "%1 songs · Duration: %2",
                len(items),
                format_time(sum(item["duration"] for item in items)),
            )
        )

    def _open_section(self, name):
        self._set_section(name)
        if self.search_type.findData(name) >= 0:
            self._choose_search_type(name)
        self.back_stack.clear()
        self._update_back()
        if name == HISTORY_SECTION:
            self._show_history()
            return
        if name == QUEUE_SECTION:
            self._show_queue()
            self.queue_editor.restore_selection()
            # In the middle, so the following songs are seen too.
            self.list.scrollTo(
                self.model.index(self.queue["position"]),
                QAbstractItemView.ScrollHint.PositionAtCenter)
            return
        if name == SAVED_SECTION:
            self._show_saved_queues()
            return
        label, path, params = self.sections[name]
        if self.authorized:
            self._open(label, path, params)
            return
        self.location = None
        self.heading.setText(label)
        self.model.set_items([])
        self._show_message(
            i18nc("@info", "Sign in to see your library.") if self.is_ready
            else i18nc("@info", "Connecting to Apple Music…"))

    def _show_queue(self):
        self.location = None
        self.heading.setText(self.section_labels[QUEUE_SECTION])
        self.model.set_items(
            self.queue["items"],
            i18nc("@info", "Loading the queue…") if self.session.restoring
            else i18nc("@info", "The queue is empty."),
            movable=True,
        )

    def _show_history(self):
        self.location = None
        self.heading.setText(self.section_labels[HISTORY_SECTION])
        self.model.set_items(
            list(self.played.items),
            i18nc("@info", "You have not played any song yet."),
        )

    def _show_tree(self, visible):
        """Show the tree of the saved queues instead of the list."""
        self.saved_queues.setVisible(visible)
        self.list.setVisible(not visible)

    def _show_saved_queues(self):
        self.location = None
        self.heading.setText(self.section_labels[SAVED_SECTION])
        self.model.set_items([])
        self._show_tree(True)
        self._show_saved_message()

    def _show_saved_message(self):
        """Tell that there are no saved queues, if they should be seen."""
        if not self.saved_queues.isHidden():
            self._show_message(
                "" if self.saved_queues.model.rowCount()
                else i18nc("@info", "You have not saved any queue yet."))

    def _show_saved_songs(self, name, songs):
        self._push_back(self._show_saved_queues)
        self.heading.setText(name)
        self._show_tree(False)
        self.model.set_items(songs)
        self.list.setFocus()

    def _add_saved_songs(self, songs):
        self._send_songs("enqueue", songs, False)
        self.statusBar().showMessage(self._added_text(len(songs)), 5000)

    def _send_songs(self, command, songs, *args):
        self.backend.command(
            command, [song["id"] for song in songs],
            [song["catalogId"] or song["id"] for song in songs], *args)

    @staticmethod
    def _added_text(count):
        return i18ncp(
            "@info:status",
            "%1 song added to the queue",
            "%1 songs added to the queue",
            count,
        )

    def _open(self, title, path, params, accept=None, arrange=None):
        self.location = (title, path, params, accept, arrange)
        self.heading.setText(title)
        self.model.load(path, params, accept, arrange)

    def _search(self):
        term = self.search.text().strip()
        if not term or not self.is_ready:
            return
        self.searches.add(term)
        kind = self.search_type.currentData()
        matches = SEARCH_FILTERS.get(kind)
        accept = matches and (lambda item: matches(term, item))
        if kind == ALBUM_ARTIST:
            kind = "albums"
        section = kind
        if self.search_scope.currentData() == "library":
            path, kind = "/v1/me/library/search", f"library-{kind}"
        else:
            path = "/v1/catalog/{storefront}/search"
        self._set_section(SEARCH_SECTION)
        self._select_section(section)
        self.back_stack.clear()
        self._update_back()
        self._open(i18nc("@title", "Results for “%1”", term), path,
                   {"term": term, "types": kind, "limit": SEARCH_LIMIT},
                   accept)

    def _activate(self, index):
        if self.section == QUEUE_SECTION:
            self.backend.command("jump", index.row())
            return
        item = self.model.items[index.row()]
        if item["type"] in SONG_TYPES:
            self.enqueue(item)
        elif item["href"]:
            if self.location:
                self._push_back(partial(self._open, *self.location))
            self.filter_bar.field.clear()
            self._open(item["title"], content_path(item),
                       {"limit": PAGE_LIMIT}, arrange=content_order(item))

    def _show_item_menu(self, point):
        index = self.list.indexAt(point)
        if not index.isValid():
            return
        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        if self.section == QUEUE_SECTION:
            self.queue_editor.fill_menu(menu)
            menu.addAction(self.saved_queues.save_action)
        else:
            self._fill_item_menu(menu, self.model.items[index.row()])
        menu.popup(self.list.viewport().mapToGlobal(point))

    def _fill_item_menu(self, menu, item):
        for text, icon, place, newest in enqueue_options(
                item["type"] in ARTIST_TYPES):
            menu.addAction(
                QIcon.fromTheme(icon), text,
                lambda place=place, newest=newest:
                self.enqueue(item, place, newest))

    def enqueue(self, item, place=AT_END, newest=False):
        """Add a song, or all those of another item, to the queue.

        Args:
            item: What to add.
            place: AT_END of the queue, FOLLOWING the current song, or
                REPLACE to play it instead of the queue.
            newest: Whether the albums of an artist go from the newest to the
                oldest, instead of from the oldest to the newest.
        """
        if item["type"] in SONG_TYPES and not item["playable"]:
            self.statusBar().showMessage(
                i18nc(
                    "@info:status",
                    "This song is not available in Apple Music.",
                ),
                5000,
            )
            return
        if item["type"] not in SONG_TYPES:
            self.statusBar().showMessage(
                i18nc(
                    "@info:status", "Adding “%1” to the queue…", item["title"]
                )
            )

        def on_songs(songs, errors):
            if songs and place == REPLACE:
                self._send_songs("replace", songs)
            elif songs:
                self._send_songs("enqueue", songs, place == FOLLOWING)
            if errors:
                text = i18nc(
                    "@info:status",
                    "Some songs could not be added: %1",
                    errors[0],
                )
            elif not songs:
                text = i18nc(
                    "@info:status", "“%1” has no songs to play.", item["title"]
                )
            elif item["type"] in SONG_TYPES:
                text = i18nc(
                    "@info:status", "Added to the queue: %1", item["title"]
                )
            else:
                text = self._added_text(len(songs))
            self.statusBar().showMessage(text, 5000)

        collect_songs(self.backend, item, on_songs, newest)

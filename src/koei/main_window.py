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
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStyle,
    QTabBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .account import Account
from .additions import AT_END, REPLACE, QueueAdder
from .album_years import AlbumYears
from .artwork import ArtworkLoader
from .constants import (
    APP_TITLE,
    DEFAULT_VOLUME,
    HEADER_TYPE,
    ORGANIZATION,
    PLAYING_SONG_TYPE,
    SETTINGS_NAME,
    SONG_TYPES,
    STATE_PLAYING,
)
from .discs import learn_discs
from .fetch import PAGE_LIMIT
from .filter_bar import FilterBar, matches_item
from .history import History
from .i18n import i18nc, i18ncp
from .item_menu import ItemMenu
from .menus import Menus
from .model import ItemModel
from .places import Page, Place, chart_pages, find_related, item_pages
from .player_bar import PlayerBar
from .playlist_dialog import PlaylistDialog
from .queue_editor import QueueEditor
from .saved_queues_page import SavedQueuesPage
from .search import (
    ALBUM_ARTIST,
    CATALOG_SEARCH,
    EVERYTHING,
    FILTERED_TYPES,
    LIBRARY_SEARCH,
    SEARCH_LIMIT,
    TYPES,
    SearchFilter,
    find_artist_albums,
    in_groups,
    type_label,
)
from .session import Session
from .sleep_timer import SleepTimer
from .song_lyrics import SongLyrics
from .song_panel import SongPanel
from .sorting import SortBox
from .suggestions import Suggestions
from .tray import TrayIcon
from .utils import format_time
from .widgets import (
    ElidedLabel,
    ItemDelegate,
    ItemList,
    SearchBox,
    Sidebar,
)

# Time that the messages of the status bar are shown.
STATUS_MS = 5000
RECENT_LIMIT = 25
# Results of a search after which a filter does not ask for more by itself.
MAX_FILTERED_RESULTS = 500
# Pages of a search of the catalog after which all the results are shown, if
# none is what the user asks for. The best ones are always in the first pages.
CATALOG_PATIENCE = 2

QUEUE_SECTION = "queue"
SAVED_SECTION = "saved"
SEARCH_SECTION = "search"
RECENT_SECTION = "recent"
HISTORY_SECTION = "history"
CHARTS_SECTION = "charts"
# What is opened from the others, such as the songs of an album.
OPENED_SECTION = "opened"

# Keys with which the mouse selects several items.
SELECTION_KEYS = (
    Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)


def library_sections():
    """Return the label, API path and parameters of each library section."""
    page = {"limit": PAGE_LIMIT}
    return {
        "artists": (
            i18nc("@title section", "Artists"),
            "/v1/me/library/artists",
            # Only the artists of the catalog have pictures.
            {**page, "include": "catalog"},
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
        self.adder = QueueAdder(backend, self)
        self.adder.message.connect(self.show_status)
        self.account = Account(backend, self)
        self.account.message.connect(self.show_status)
        self.item_menu = ItemMenu(self, self.account)
        self.artwork = ArtworkLoader(backend, self)
        self.sections = library_sections()
        labels = {name: label for name, (label, _path, _params)
                  in self.sections.items()}
        recent = labels.pop(RECENT_SECTION)
        # In the order of the sidebar.
        self.section_labels = {
            **labels,
            HISTORY_SECTION: i18nc("@title section", "History"),
            RECENT_SECTION: recent,
            CHARTS_SECTION: i18nc("@title section", "Charts"),
            QUEUE_SECTION: i18nc("@title section", "Queue"),
            SAVED_SECTION: i18nc("@title section", "Saved queues"),
        }
        self.queue = {"position": -1, "items": []}
        self.section = RECENT_SECTION
        # Lists that are open, one for each tab, the one that is shown, and how
        # many have been opened.
        self.pages = []
        self.shown_tab = 0
        self.openings = 0
        self.back_stack = []
        # Search that is open, if it needs the player or the account of the
        # user.
        self.waiting_search = None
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
            i18nc("@item:inlistbox what to search for", "Everything"),
            EVERYTHING)
        for kind in TYPES:
            self.search_type.addItem(type_label(kind), kind)
        self.search_type.insertItem(
            self.search_type.findData("albums"),
            i18nc("@item:inlistbox", "Album artist"), ALBUM_ARTIST)
        for combo in (self.search_scope, self.search_type):
            combo.activated.connect(self._search)
        self.suggestions = Suggestions(
            backend, self.search_box,
            lambda: self.search_scope.currentData() == "catalog", self)
        self.suggestions.chosen.connect(self._search)
        web_button = QPushButton(i18nc("@action:button", "Apple website"))
        web_button.setToolTip(
            i18nc(
                "@info:tooltip", "Show the web player, for example to sign out"
            )
        )
        web_button.clicked.connect(self.show_web)

        self.sidebar = Sidebar(self.section_labels)
        self.sidebar.select(self.section)
        self.sidebar.opened.connect(self._open_section)

        self.heading = ElidedLabel()
        font = self.heading.font()
        font.setPointSize(font.pointSize() + 4)
        font.setBold(True)
        self.heading.setFont(font)
        self.clear_played_button = self._clear_button(
            i18nc("@info:tooltip", "Clear the history of played songs"),
            self.played,
        )
        self.clear_played_button.hide()
        self.reload_button = QToolButton()
        self.reload_button.setIcon(QIcon.fromTheme(
            "view-refresh", self.style().standardIcon(
                QStyle.StandardPixmap.SP_BrowserReload)))
        self.reload_button.setToolTip(
            i18nc("@info:tooltip", "Load this list again"))
        self.reload_button.hide()
        self.sort_box = SortBox(self.settings)
        self.sort_box.chosen.connect(
            lambda: self._open_section(self.section))
        self.queue_summary = QLabel()
        self.queue_summary.setTextFormat(Qt.TextFormat.PlainText)
        self.queue_summary.hide()
        self.message = QLabel(i18nc("@info", "Connecting to Apple Music…"))
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setWordWrap(True)
        self.retry_button = QPushButton(i18nc("@action:button", "Retry"))
        self.retry_button.hide()
        self.tabs = QTabBar()
        self.tabs.setExpanding(False)
        self.tabs.setDrawBase(False)
        self.tabs.hide()
        self.tabs.currentChanged.connect(self._open_tab)
        self.model = ItemModel(backend, self)
        self.reload_button.clicked.connect(self.model.reload)
        self.retry_button.clicked.connect(self.model.retry)
        self.model.status_changed.connect(self._on_model_status)
        self.model.can_retry.connect(self._on_can_retry)
        self.model.sorts_changed.connect(self.sort_box.set_orders)
        self.delegate = ItemDelegate(self.artwork, self)
        self.album_years = AlbumYears(backend, self)
        self.album_years.changed.connect(
            lambda: self.list.viewport().update())
        self.list = ItemList()
        self.list.setModel(self.model)
        self.list.setItemDelegate(self.delegate)
        self.list.activated.connect(self._activate)
        self.list.clicked.connect(self._on_clicked)
        self.list.customContextMenuRequested.connect(self._show_item_menu)
        self.queue_editor = QueueEditor(backend, self.list, self.adder, self)
        self.queue_editor.message.connect(self.show_status)
        self.filter_bar = FilterBar(self.settings)
        self.filter_bar.changed.connect(self._apply_filter)
        self.is_filter_valid = True
        self.status_text = self.message.text()
        self.saved_queues = SavedQueuesPage()
        self.saved_queues.hide()
        self.saved_queues.opened.connect(self._show_saved_songs)
        self.saved_queues.replace_requested.connect(
            partial(self.adder.add, place=REPLACE))
        self.saved_queues.add_requested.connect(
            partial(self.adder.add, place=AT_END))
        self.saved_queues.message.connect(self.show_status)
        self.saved_queues.model.changed.connect(self._show_saved_message)
        self.saved_queues.hidden_selected.connect(self.filter_bar.field.clear)
        self.save_queue_button = QToolButton()
        self.save_queue_button.setDefaultAction(self.saved_queues.save_action)
        self.save_queue_button.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.save_queue_button.hide()
        self.artwork.loaded.connect(
            lambda _url: self.list.viewport().update())

        self.trouble = QLabel()
        self.trouble.setTextFormat(Qt.TextFormat.PlainText)
        self.trouble.hide()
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
        heading_layout.addWidget(self.sort_box)
        heading_layout.addWidget(self.reload_button)
        heading_layout.addWidget(self.clear_played_button)
        heading_layout.addWidget(self.queue_summary)
        heading_layout.addWidget(self.save_queue_button)
        message_layout = QHBoxLayout()
        message_layout.addWidget(self.message, 1)
        message_layout.addWidget(self.retry_button)
        content_layout.addLayout(heading_layout)
        content_layout.addWidget(self.tabs)
        content_layout.addLayout(message_layout)
        content_layout.addWidget(self.list, 1)
        content_layout.addWidget(self.saved_queues, 1)
        content_layout.addWidget(self.filter_bar)
        volume = self.settings.value("volume", DEFAULT_VOLUME, int)
        self.lyrics = SongLyrics(backend, self.settings, self)
        self.panel = SongPanel(
            backend, self.artwork, self.account, volume, self.lyrics)
        self.splitter = splitter = QSplitter()
        splitter.addWidget(self.sidebar)
        splitter.addWidget(content)
        splitter.addWidget(self.panel)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([180, 660, 360])
        splitter.setCollapsible(2, False)
        self.player = PlayerBar(
            backend, self.artwork, self.account, volume)
        for controls in (self.player, self.panel.controls):
            controls.panel_toggled.connect(self.show_panel)
            controls.menu_requested.connect(self._show_song_menu)
        self.panel.tabs.currentChanged.connect(self._show_bar)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addLayout(top)
        layout.addWidget(self.trouble)
        layout.addWidget(self.notice)
        layout.addWidget(splitter, 1)
        layout.addWidget(self.player)
        self.setCentralWidget(central)

        self.sleep_timer = SleepTimer(backend, self)
        self.sleep_timer.finished.connect(lambda: self.show_status(i18nc(
            "@info:status", "The sleep timer has paused the music."), 0))
        self.menus = Menus(self)
        self.tray = TrayIcon(self)
        self.search_box.set_terms(self.searches.items)
        self.searches.changed.connect(
            lambda: self.search_box.set_terms(self.searches.items))
        self.played.changed.connect(self._on_played_changed)

        backend.ready.connect(self._on_ready)
        self.session = Session(backend, self.settings, self)
        backend.page_lost.connect(self._on_page_lost)
        backend.trouble.connect(self._show_trouble)
        backend.state_changed.connect(self._on_state)
        backend.queue_changed.connect(self._on_queue)
        backend.restored.connect(self._on_restored)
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

    def show_status(self, text, duration=STATUS_MS):
        """Show a text in the status bar for a while, or always with 0."""
        self.statusBar().showMessage(text, duration)

    def controls(self):
        """Return the playback controls that are seen."""
        return (self.panel.controls if self.player.isHidden()
                else self.player)

    def _save(self):
        # Without sound, the next time would look like an error.
        self.settings.setValue("volume", self.player.audible_volume)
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
        self.sidebar.select(name)
        self._open_section(name)

    def go_back(self):
        """Return to the list from which the current one was opened.

        It is not asked for again, and it is as the user left it.
        """
        if not self.back_stack:
            return
        place = self.back_stack.pop()
        self._update_back()
        if place.reopen:
            place.reopen()
            return
        self._set_section(place.section)
        if place.pages:
            self._show_pages(place.title, place.pages, place.tab)
        elif place.section == SAVED_SECTION:
            self._show_saved_queues()
            self.saved_queues.tree.setFocus()
        else:
            # What they have may be something else now.
            if place.section == QUEUE_SECTION:
                self._show_queue()
                self.queue_editor.restore_selection(place.selected)
            else:
                self._show_history()
                self.list.select_rows([
                    row for row, item in enumerate(self.model.items)
                    if item["id"] in place.selected])
        self.filter_bar.field.setText(place.filter_text)
        if place.pages:
            page = place.pages[place.tab]
            self.list.return_to(page.row, page.position)
        else:
            self.list.move_to(place.position)

    def _update_back(self):
        self.back_button.setEnabled(bool(self.back_stack))
        self.menus.back.setEnabled(bool(self.back_stack))

    def clear_history(self, history):
        """Clear the played songs or the searches, if the user agrees."""
        answer = QMessageBox.question(
            self, i18nc("@title:window", "Clear History"),
            i18nc("@info", "Do you want to clear the history of played songs?")
            if history is self.played
            else i18nc("@info", "Do you want to clear the search history?"))
        if answer == QMessageBox.StandardButton.Yes:
            history.clear()

    def _clear_button(self, tooltip, history):
        button = QToolButton()
        icon = QIcon.fromTheme("edit-clear-history")
        if icon.isNull():
            icon = self.style().standardIcon(
                QStyle.StandardPixmap.SP_TrashIcon)
        button.setIcon(icon)
        button.setToolTip(tooltip)
        button.setEnabled(bool(history.items))
        button.clicked.connect(lambda: self.clear_history(history))
        history.changed.connect(
            lambda: button.setEnabled(bool(history.items)))
        return button

    def _choose_search_type(self, kind):
        self.search_type.setCurrentIndex(self.search_type.findData(kind))

    def _show_message(self, text):
        self.status_text = text
        self._update_message()

    def _update_message(self):
        """Show what is known about the list, or else about its filter."""
        text = self.status_text or self._filter_text() or self._notice_text()
        self.message.setText(text)
        self.message.setVisible(bool(text))

    def _notice_text(self):
        """Return what the user has to know about what the list shows."""
        count = self.session.missing_count
        if self.section == QUEUE_SECTION and count:
            return i18ncp(
                "@info",
                "%1 song of the queue could not be loaded. Koei will try it "
                "again the next time that it starts.",
                "%1 songs of the queue could not be loaded. Koei will try "
                "them again the next time that it starts.", count)
        return self.model.notice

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
        can_reload = self.model.source is not None
        self.reload_button.setVisible(can_reload)
        self.menus.reload.setEnabled(can_reload)
        self.retry_button.setVisible(self.model.has_failed)
        self._load_filtered()
        self._show_message(text)

    def _on_can_retry(self):
        # Otherwise, it is asked for when the user gets there.
        if self.list.is_at_end():
            self.model.fetchMore()

    def _load_filtered(self):
        """Ask for more items if those that pass the filter are few.

        The list only does it when its last row is seen, and it may be hidden.
        """
        is_search = bool(self.pages) and self.pages[self.shown_tab].path in (
            CATALOG_SEARCH, LIBRARY_SEARCH)
        if (self.list.accept and self.model.canFetchMore()
                and not (is_search
                         and len(self.model.items) >= MAX_FILTERED_RESULTS)
                and self.list.is_at_end()):
            self.model.fetchMore()

    def _leave(self, row=-1):
        """Make Back return to the list that is open.

        Args:
            row: Number of the item from which another list is opened.
        """
        place = Place(
            self.section, self.heading.full_text, self.pages, self.shown_tab,
            self.filter_bar.field.text())
        if self.pages:
            self._keep_page(self.pages[self.shown_tab], row)
        elif self.section in (QUEUE_SECTION, HISTORY_SECTION):
            place.selected = self.queue_editor.selected_ids()
            place.position = self.list.verticalScrollBar().value()
        elif self.section != SAVED_SECTION:
            place.reopen = self.waiting_search or partial(
                self.go_to_section, self.section)
        self.back_stack.append(place)
        self._update_back()
        self._set_section(OPENED_SECTION)

    def _keep_page(self, page, row=-1):
        """Remember how a list is before showing another one."""
        rows = self.list.selected_rows()
        page.row = row if row >= 0 or not rows else rows[0]
        page.position = self.list.verticalScrollBar().value()
        page.contents = self.model.contents()

    def _show_pages(self, title, pages, tab=0):
        """Show a list, or several ones with a tab for each."""
        self.heading.set_full_text(title)
        self.pages = pages
        self.tabs.blockSignals(True)
        while self.tabs.count():
            self.tabs.removeTab(0)
        for page in pages:
            self.tabs.addTab(page.label)
        self.tabs.setCurrentIndex(tab)
        self.tabs.blockSignals(False)
        self.tabs.setVisible(len(pages) > 1)
        self.shown_tab = tab
        self._show_page(pages[tab])

    def _show_page(self, page):
        if page.contents:
            self.model.restore(page.contents)
        elif page.path:
            self.model.load(page.path, page.params, **page.options)
        else:
            self.model.set_items(page.items)

    def _open_tab(self, tab):
        """Show the list of another tab, as it was left."""
        self._keep_page(self.pages[self.shown_tab])
        self.shown_tab = tab
        self.openings += 1
        self.filter_bar.field.clear()
        page = self.pages[tab]
        was_open = page.contents is not None
        self._show_page(page)
        if was_open:
            self.list.return_to(page.row, page.position)

    def open_item(self, item, row=-1):
        """Show the contents of an album, a playlist or an artist.

        Args:
            item: What to open.
            row: Its number in the list, if it is there.
        """
        self._leave(row)
        self._show_pages(item["title"], item_pages(item))
        self.list.setFocus()

    def go_to(self, item, relation):
        """Open the album or the artists of a song, or those of an album.

        Args:
            item: Song or album.
            relation: "albums" or "artists".
        """
        loading = i18nc("@info:status", "Loading…")
        self.show_status(loading, 0)
        openings = self.openings

        def on_found(items, error):
            if self.statusBar().currentMessage() == loading:
                self.statusBar().clearMessage()
            if openings != self.openings:
                return  # The user has gone somewhere else.
            if error:
                self.show_status(
                    i18nc("@info:status", "Could not load: %1", error))
            elif not items:
                self.show_status(
                    i18nc("@info:status", "Apple Music does not have it."))
            elif len(items) == 1 or relation == "albums":
                self.open_item(items[0])
            else:
                self._leave()
                self._show_pages(
                    i18nc("@title", "Artists of “%1”", item["title"]),
                    [Page(items=items)])

        find_related(self.backend, item, relation, on_found)

    def add_to_playlist(self, items):
        """Add the songs of some items to the playlist that is chosen."""
        dialog = PlaylistDialog(self.account, self)
        dialog.exec()
        if dialog.playlist:
            self.account.add_to_playlist(items, dialog.playlist)
        dialog.deleteLater()

    def _sign_in(self):
        self.signing_in = True
        self.show_web()

    def _on_ready(self, _authorized):
        self.is_ready = True
        self.trouble.hide()
        self.backend.command("volume", self.player.volume.value() / 100)
        self._repeat_search()
        if self.section == CHARTS_SECTION and not self.pages:
            self._open_section(CHARTS_SECTION)

    def _on_page_lost(self):
        self.is_ready = False

    def _show_trouble(self, text):
        self.trouble.setText(text)
        self.trouble.show()

    def _on_restored(self, _result):
        # If nothing has arrived, it does not seem to be loading any longer.
        if self.section == QUEUE_SECTION and not self.queue["items"]:
            self._show_queue()
        self._update_message()

    def _on_state(self, state):
        if state["authorized"] != self.authorized:
            self.authorized = state["authorized"]
            self.notice.setVisible(not self.authorized)
            if self.authorized and self.signing_in:
                self.signing_in = False
                self.backend.view.hide()
            if self.section in self.sections:
                self._open_section(self.section)
            elif self.section == QUEUE_SECTION and not self.queue["items"]:
                self._show_queue()
            self._repeat_search()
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
        """Prepare the window for a list, without the previous one."""
        self.filter_bar.field.clear()
        self.section = name
        self.openings += 1
        self.pages = []
        self.shown_tab = 0
        self.waiting_search = None
        self.tabs.hide()
        self.sort_box.set_section(name)
        self.clear_played_button.setVisible(name == HISTORY_SECTION)
        in_queue = name == QUEUE_SECTION
        self.save_queue_button.setVisible(in_queue)
        self._show_tree(name == SAVED_SECTION)
        self.delegate.album_years = self.album_years if in_queue else None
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
        label = self.section_labels[name]
        if name == CHARTS_SECTION and self.is_ready:
            self._show_pages(label, chart_pages())
        elif name in self.sections and self.authorized:
            _label, path, params = self.sections[name]
            params, options = self.sort_box.options(name, params)
            self._show_pages(label, [Page(path, params, options=options)])
        else:
            self._show_unavailable(label)

    def _show_unavailable(self, title):
        """Tell why a list cannot be shown yet."""
        self.heading.set_full_text(title)
        self.sort_box.hide()
        self.model.set_items([])
        self._show_message(
            i18nc("@info", "Sign in to see your library.") if self.is_ready
            else i18nc("@info", "Connecting to Apple Music…"))

    def _show_queue(self):
        self.heading.set_full_text(self.section_labels[QUEUE_SECTION])
        if self.session.needs_account:
            text = i18nc("@info", "Sign in to get your queue back.")
        elif self.session.restoring:
            text = i18nc("@info", "Loading the queue…")
        else:
            text = i18nc("@info", "The queue is empty.")
        self.model.set_items(self.queue["items"], text, movable=True)

    def _show_history(self):
        self.heading.set_full_text(self.section_labels[HISTORY_SECTION])
        self.model.set_items(
            list(self.played.items),
            i18nc("@info", "You have not played any song yet."),
        )

    def _show_tree(self, visible):
        """Show the tree of the saved queues instead of the list."""
        self.saved_queues.setVisible(visible)
        self.list.setVisible(not visible)

    def _show_saved_queues(self):
        self.heading.set_full_text(self.section_labels[SAVED_SECTION])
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
        self._leave()
        self._show_pages(name, [Page(items=songs)])
        self.list.setFocus()

    def _search(self):
        self.suggestions.dismiss()
        term = self.search.text().strip()
        if term:
            self.searches.add(term)
            self._find(term, self.search_type.currentData(),
                       self.search_scope.currentData() == "library")

    def _find(self, term, kind, in_library):
        """Show the results of a search, when it can be done."""
        self._set_section(SEARCH_SECTION)
        self.sidebar.select(
            {EVERYTHING: "", ALBUM_ARTIST: "albums"}.get(kind, kind))
        self.back_stack.clear()
        self._update_back()
        title = i18nc("@title", "Results for “%1”", term)
        if not self.is_ready or (in_library and not self.authorized):
            self._show_unavailable(title)
            self.waiting_search = partial(self._find, term, kind, in_library)
            return
        self._show_pages(title, [self._search_page(term, kind, in_library)])

    def _search_page(self, term, kind, in_library):
        """Return the list with the results of a search."""
        types = {EVERYTHING: TYPES, ALBUM_ARTIST: ("albums",)}.get(
            kind, (kind,))
        params = {"term": term, "limit": SEARCH_LIMIT}
        options = {}
        if kind == EVERYTHING:
            # Apple only has more pages if there is a single type.
            options.update(
                arrange=partial(in_groups, term), limit=SEARCH_LIMIT)
        elif kind in FILTERED_TYPES:
            options["accept"] = SearchFilter(kind, term)
        if in_library:
            params["types"] = ",".join(f"library-{name}" for name in types)
            if "artists" in types:
                params["include[library-artists]"] = "catalog"
            return Page(LIBRARY_SEARCH, params, options=options)
        params["types"] = ",".join(types)
        options["patience"] = CATALOG_PATIENCE
        if kind == ALBUM_ARTIST:
            # The search of albums does not give all those of an artist.
            options["find_first"] = partial(
                find_artist_albums, self.backend, term)
        return Page(CATALOG_SEARCH, params, options=options)

    def _open_group(self, row):
        """Show all the results of the type that a row names."""
        header = self.model.items[row]
        if not header["hasMore"]:
            return
        search = self.pages[0]
        term, kind = search.params["term"], header["id"]
        page = self._search_page(term, kind, search.path == LIBRARY_SEARCH)
        if "accept" in page.options:
            # Those of the group are also among them.
            page.options["accept"] = SearchFilter(EVERYTHING, term)
        title = self.heading.full_text
        self._leave(row)
        self._show_pages(f"{title} · {header['title']}", [page])
        self.list.setFocus()

    def _repeat_search(self):
        """Do the search that is open, if it could not be done before."""
        if self.waiting_search:
            self.waiting_search()

    def _chosen_items(self, index):
        """Return the selected items, or only that of a row without them."""
        rows = self.list.selected_rows()
        if index.row() not in rows:
            rows = [index.row()]
        return [self.model.items[row] for row in rows]

    def _activate(self, index):
        if QApplication.keyboardModifiers() & SELECTION_KEYS:
            # It is being selected, and the desktop opens with one click.
            return
        if self.section == QUEUE_SECTION:
            self.backend.command("jump", index.row())
            return
        items = self._chosen_items(index)
        item = self.model.items[index.row()]
        if item["type"] == HEADER_TYPE:
            self._open_group(index.row())
        elif all(item["type"] in SONG_TYPES for item in items):
            self.adder.add(items)
        elif item["href"]:
            self.open_item(item, index.row())

    def _on_clicked(self, index):
        """Open a group of results, whose row cannot be selected."""
        # With some desktops, a click already activates the rows.
        if (self.model.items[index.row()]["type"] == HEADER_TYPE
                and not self.list.style().styleHint(
                    QStyle.StyleHint.SH_ItemView_ActivateItemOnSingleClick,
                    None, self.list)):
            self._activate(index)

    def _new_menu(self):
        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        return menu

    def _show_item_menu(self, point):
        index = self.list.indexAt(point)
        if not index.isValid() or (
                self.model.items[index.row()]["type"] == HEADER_TYPE):
            return
        menu = self._new_menu()
        self.fill_item_menu(menu, self._chosen_items(index))
        menu.popup(self.list.viewport().mapToGlobal(point))

    def fill_item_menu(self, menu, items):
        """Add to a menu what can be done with some items of the list."""
        if self.section != QUEUE_SECTION:
            self.item_menu.fill_additions(menu, items)
            self.item_menu.fill(menu, items)
            return
        self.queue_editor.fill_menu(menu)
        menu.addAction(self.saved_queues.save_action)
        menu.addSeparator()
        self.item_menu.fill(menu, items)

    def _show_song_menu(self, point):
        """Show what can be done with the song that is playing."""
        menu = self._new_menu()
        self.item_menu.fill(menu, [self.backend.state["item"]])
        menu.popup(point)

    def fill_selection_menu(self, menu):
        """Put in a menu what can be done with the selected items."""
        menu.clear()
        items = [] if self.list.isHidden() else [
            self.model.items[row] for row in self.list.selected_rows()]
        if items:
            self.item_menu.fill(menu, items)
        if menu.isEmpty():
            menu.addAction(i18nc(
                "@action:inmenu", "Nothing can be done with the selection"
            )).setEnabled(False)

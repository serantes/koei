"""Panel with the current song, its controls, its lyrics and its details."""

from html import escape

from PySide6.QtCore import QDate, QLocale, Qt
from PySide6.QtGui import QAction, QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QStackedWidget,
    QTabBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .discs import shown_disc
from .i18n import i18nc
from .lyrics.translator import LANGUAGES
from .lyrics_widgets import (
    LyricsEditor,
    LyricsView,
    SongPicker,
    error_label,
    show_error,
)
from .player_bar import PlayerControls
from .song_lyrics import ROMANIZE, TRANSLATE
from .utils import format_time
from .web_search import SearchableTextView
from .widgets import ElidedLabel

MIN_WIDTH = 320
# Part of the height that the cover may take, to leave space for the details.
COVER_HEIGHT = 0.45
# Parts of the width of the progress bar and the volume.
PROGRESS_STRETCH, VOLUME_STRETCH = 4, 1
DETAILS_TAB, LYRICS_TAB = range(2)


def format_date(text):
    """Return a date in the format of the user, or as it is."""
    date = QDate.fromString(text, Qt.DateFormat.ISODate)
    if not date.isValid():
        return text
    return QLocale().toString(date, QLocale.FormatType.ShortFormat)


def song_details(item):
    """Return the labels and values of what is known about a song."""
    rows = (
        (i18nc("@label", "Title"), item["title"]),
        (i18nc("@label", "Artist"), item["artist"]),
        (i18nc("@label", "Album"), item["album"]),
        (i18nc("@label", "Album artist"), item.get("albumArtist")),
        (i18nc("@label", "Disc"), shown_disc(item)),
        (i18nc("@label", "Track"), item.get("track")),
        (i18nc("@label", "Genre"), ", ".join(item.get("genres", []))),
        (i18nc("@label", "Date"), format_date(item.get("released", ""))),
        (i18nc("@label", "Composer"), item.get("composer")),
        (i18nc("@label", "Length"),
         format_time(item["duration"]) if item["duration"] else ""),
        (i18nc("@label", "Content"),
         i18nc("@item content of a song", "Explicit")
         if item.get("explicit") else ""),
        ("ISRC", item.get("isrc")))
    return [(label, str(value)) for label, value in rows if value]


class SongControls(PlayerControls):
    """Controls in a column, under the cover."""

    cover_pixels = 600

    def __init__(self, backend, artwork, account, volume, parent=None):
        super().__init__(backend, artwork, account, volume, parent)
        for label in (self.title, self.subtitle):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.panel_button.setToolTip(
            i18nc("@info:tooltip", "Hide the song panel")
        )
        song = QGridLayout()
        song.addWidget(self.title, 0, 1)
        song.addWidget(self.subtitle, 1, 1)
        song.addWidget(self.favorite_button, 0, 2, 2, 1)
        song.setColumnStretch(1, 1)
        times = QHBoxLayout()
        times.addWidget(self.elapsed)
        times.addStretch()
        times.addWidget(self.total)
        sliders = QGridLayout()
        sliders.addWidget(self.position, 0, 0)
        sliders.addWidget(self.mute_button, 0, 1)
        sliders.addWidget(self.volume, 0, 2)
        sliders.addLayout(times, 1, 0)
        sliders.setColumnStretch(0, PROGRESS_STRETCH)
        sliders.setColumnStretch(2, VOLUME_STRETCH)
        buttons = QHBoxLayout()
        for button in (self.shuffle_button, self.previous_button,
                       self.play_button, self.next_button,
                       self.repeat_button):
            buttons.addStretch()
            buttons.addWidget(button)
        buttons.addStretch()
        self.play_button.setIconSize(self.play_button.iconSize() * 1.6)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.cover)
        layout.addLayout(song)
        layout.addLayout(sliders)
        layout.addLayout(buttons)

    def _show_times(self, second):
        """Show a position of the song, and the time that is left."""
        super()._show_times(second)
        left = max(self.position.maximum() - int(second), 0)
        self.total.setText(f"-{format_time(left)}")


class SongPanel(QWidget):
    """Panel with two tabs: the current song with its controls, and lyrics."""

    def __init__(self, backend, artwork, account, volume, lyrics,
                 parent=None):
        super().__init__(parent)
        self.backend = backend
        self.lyrics = lyrics
        self.details = []
        self.setMinimumWidth(MIN_WIDTH)
        self.controls = SongControls(backend, artwork, account, volume)

        self.tabs = QTabBar()
        self.tabs.setExpanding(True)
        self.tabs.setDrawBase(False)
        self.tabs.addTab(
            QIcon.fromTheme("documentinfo"), i18nc("@title:tab", "Details")
        )
        self.tabs.addTab(
            QIcon.fromTheme("view-media-lyrics"), i18nc("@title:tab", "Lyrics")
        )
        self.copy_button = self._button(
            "edit-copy", i18nc("@action:button", "Copy")
        )
        if not self.copy_button.icon().isNull():
            self.copy_button.setToolButtonStyle(
                Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.copy_button.setToolTip(i18nc("@info:tooltip", "Copy"))
        self.copy_button.clicked.connect(self._copy)

        # The button translates, and its menu has the other options.
        self.language_button = self._button(
            "preferences-desktop-locale", i18nc("@action:button", "Language")
        )
        self.language_button.setCheckable(True)
        self.language_button.setPopupMode(
            QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.language_button.clicked.connect(
            lambda checked: lyrics.set_mode(TRANSLATE if checked else ""))
        menu = QMenu(self)
        menu.setToolTipsVisible(True)
        self.mode_actions = {}
        for mode, text, tooltip in (
                (TRANSLATE, "", i18nc(
                    "@info:tooltip",
                    "Google receives the lyrics to translate them")),
                (ROMANIZE, i18nc("@action:inmenu", "Romanize"), i18nc(
                    "@info:tooltip",
                    "Show Japanese and Korean lyrics in Latin letters"))):
            action = menu.addAction(text)
            action.setCheckable(True)
            action.setToolTip(tooltip)
            action.triggered.connect(
                lambda checked, mode=mode:
                lyrics.set_mode(mode if checked else ""))
            self.mode_actions[mode] = action
        self.language_button.setMenu(menu)
        # The button searches, and its menu has the other option.
        self.search_action = QAction(
            QIcon.fromTheme("edit-find"),
            i18nc("@action:button", "Search…"), self)
        # Otherwise, the button would not have the ellipsis.
        self.search_action.setIconText(self.search_action.text())
        self.search_action.setToolTip(
            i18nc("@info:tooltip", "Look for this song under another name"))
        self.edit_action = QAction(
            QIcon.fromTheme("document-edit"),
            i18nc("@action:button", "Edit"), self)
        self.search_menu = QMenu(self)
        self.restore_action = QAction(
            QIcon.fromTheme("edit-undo"),
            i18nc("@action:inmenu", "Restore previous lyrics"), self)
        self.restore_action.triggered.connect(lambda: lyrics.restore())
        self.search_menu.addActions([
            self.search_action, self.edit_action, self.restore_action])
        self.search_button = self._button("", "")
        self.search_button.setMenu(self.search_menu)
        self.search_button.setPopupMode(
            QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.source = ElidedLabel()
        self.source.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.error = error_label()
        self.message = QLabel()
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message.setWordWrap(True)
        self.view = LyricsView()
        self.view.line_clicked.connect(self._seek)
        self.lyrics_page = self._create_lyrics_page()
        self.details_view = SearchableTextView()
        self.details_view.setFrameShape(SearchableTextView.Shape.NoFrame)
        self.details_page = QWidget()
        details_layout = QVBoxLayout(self.details_page)
        details_layout.setContentsMargins(0, 0, 0, 0)
        details_layout.addWidget(self.controls)
        details_layout.addWidget(self.details_view, 1)
        self.editor = LyricsEditor(lyrics)
        self.picker = SongPicker(lyrics)
        self.edit_action.triggered.connect(
            lambda: self._open_tool(self.editor))
        self.search_action.triggered.connect(
            lambda: self._open_tool(self.picker))
        # What the tab of the lyrics shows: they, their editor or the search.
        self.lyrics_tool = self.lyrics_page
        self.pages = QStackedWidget()
        for page in (self.details_page, self.lyrics_page, self.editor,
                     self.picker):
            self.pages.addWidget(page)
        for tool in (self.editor, self.picker):
            tool.closed.connect(self._close_tool)
        self.tabs.currentChanged.connect(self._show_page)

        tab_row = QHBoxLayout()
        tab_row.addWidget(self.tabs, 1)
        tab_row.addWidget(self.copy_button)
        tab_row.addWidget(self.controls.panel_button)
        layout = QVBoxLayout(self)
        layout.addLayout(tab_row)
        layout.addWidget(self.pages, 1)

        lyrics.changed.connect(self._show_lyrics)
        lyrics.line_changed.connect(self.view.set_line)
        backend.state_changed.connect(self._on_state)
        self._show_lyrics()

    def resizeEvent(self, event):
        """Make the cover as big as possible."""
        super().resizeEvent(event)
        margins = self.layout().contentsMargins()
        self.controls.cover.setFixedHeight(min(
            self.width() - margins.left() - margins.right(),
            int(self.height() * COVER_HEIGHT)))

    def shows_lyrics(self):
        """Return whether the lyrics are open, and so the controls are not."""
        return self.tabs.currentIndex() == LYRICS_TAB

    def _button(self, icon, text):
        button = QToolButton()
        button.setIcon(QIcon.fromTheme(icon))
        button.setText(text)
        button.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        button.setAutoRaise(True)
        return button

    def _create_lyrics_page(self):
        page = QWidget()
        buttons = QHBoxLayout()
        buttons.addWidget(self.language_button)
        buttons.addWidget(self.search_button)
        buttons.addWidget(self.source, 1)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(buttons)
        layout.addWidget(self.error)
        layout.addWidget(self.message, 1)
        layout.addWidget(self.view, 1)
        return page

    def _open_tool(self, tool):
        self.lyrics_tool = tool
        self._show_page()
        tool.open()

    def _close_tool(self):
        self.lyrics_tool = self.lyrics_page
        self._show_page()

    def _show_page(self, _index=0):
        self.pages.setCurrentWidget(
            self.lyrics_tool if self.shows_lyrics() else self.details_page)
        self._update_copy()

    def _text_to_copy(self):
        if not self.shows_lyrics():
            return "\n".join(
                f"{label}: {value}" for label, value in self.details)
        if self.lyrics_tool is self.editor:
            return self.editor.edit.toPlainText()
        return self.lyrics.lyrics.text

    def _copy(self):
        QGuiApplication.clipboard().setText(self._text_to_copy())

    def _update_copy(self):
        self.copy_button.setEnabled(bool(self._text_to_copy()))

    def _seek(self, line):
        times = self.lyrics.lyrics.times
        if 0 <= line < len(times):
            self.backend.command("seek", times[line])

    def _show_lyrics(self):
        state = self.lyrics
        has_song = state.song is not None
        self.edit_action.setEnabled(has_song)
        self.edit_action.setText(
            i18nc("@action:button", "Edit")
            if state.text or not has_song
            else i18nc("@action:button", "Create")
        )
        self._show_mode()
        self.search_action.setEnabled(has_song)
        self.restore_action.setEnabled(state.can_restore)
        self._set_search(state.online)
        if state.translating:
            source = i18nc("@info:status", "Translating…")
        elif state.searching and state.text:
            source = i18nc("@info:status", "Searching…")
        elif state.source and state.cached:
            source = i18nc(
                "@info %1 is a service; the lyrics were already downloaded",
                "From %1 (cached)", state.source)
        elif state.source:
            source = i18nc("@info", "From %1", state.source)
        else:
            source = ""
        self.source.set_full_text(source)
        failed = (
            i18nc("@info", "The search failed: %1", state.search_error)
            if state.search_error else "")
        # Without lyrics, the message in their place tells it.
        show_error(self.error, "\n".join(filter(None, (
            state.store_error, state.mode_error, state.notice,
            failed if state.lyrics.lines else ""))))
        self.view.set_lyrics(state.lyrics.lines, bool(state.lyrics.times))
        self.view.set_line(state.line)
        self.view.setVisible(bool(state.lyrics.lines))
        self.message.setVisible(not state.lyrics.lines)
        if not has_song:
            text = i18nc("@info", "Nothing is playing.")
        elif state.search_error:
            text = failed
        elif state.searching:
            text = i18nc("@info", "Searching for the lyrics…")
        else:
            text = i18nc("@info", "No lyrics.")
        self.message.setText(text)
        self._update_copy()

    def _set_search(self, online):
        """Offer to search, unless the online services are not used."""
        self.search_action.setVisible(online)
        self.search_button.setDefaultAction(
            self.search_action if online else self.edit_action)

    def _show_mode(self):
        """Show whether the lyrics are translated or romanized."""
        state = self.lyrics
        available = {
            TRANSLATE: bool(state.original.text),
            ROMANIZE: state.can_romanize}
        for mode, action in self.mode_actions.items():
            action.setEnabled(available[mode])
            action.setChecked(available[mode] and state.mode == mode)
        text = i18nc(
            "@action:inmenu %1 is a language, in itself", "Translate (%1)",
            LANGUAGES[state.target_language])
        self.mode_actions[TRANSLATE].setText(text)
        self.language_button.setToolTip(text)
        self.language_button.setEnabled(available[TRANSLATE])
        self.language_button.setChecked(
            any(action.isChecked() for action in self.mode_actions.values()))

    def _on_state(self, state):
        item = state["item"]
        details = song_details(item) if item else []
        if details == self.details:
            return
        self.details = details
        self.details_view.setHtml("<table cellpadding='4'>" + "".join(
            f"<tr><td align='right' style='white-space: nowrap'>"
            f"<b>{escape(label)}</b></td><td>{escape(value)}</td></tr>"
            for label, value in details) + "</table>")
        self._update_copy()

"""Menu bar of the main window."""

from PySide6.QtGui import QAction, QActionGroup, QIcon, QKeySequence
from PySide6.QtWidgets import QApplication, QMessageBox

from . import __version__
from .constants import APP_TITLE, REPEAT_ALL, REPEAT_NONE, REPEAT_ONE
from .i18n import i18nc
from .manual import ManualWindow
from .settings_dialog import SettingsDialog
from .sleep_timer import SleepButton, SleepMenu


class Menus:
    """Creates the menus and keeps them in step with the player."""

    def __init__(self, window):
        self.window = window
        self.manual = None
        backend = window.backend
        bar = window.menuBar()

        menu = bar.addMenu(i18nc("@title:menu", "&File"))
        self._add(
            menu,
            i18nc("@action:inmenu", "Apple &website"),
            window.show_web,
            icon="internet-services",
        )
        menu.addSeparator()
        self.quit = self._add(
            menu,
            i18nc("@action:inmenu", "&Quit"),
            window.quit,
            "Ctrl+Q",
            "application-exit",
        )

        menu = bar.addMenu(i18nc("@title:menu", "&Playback"))
        self.play = self._add(
            menu,
            i18nc("@action:inmenu", "&Play"),
            backend.toggle,
            "Ctrl+Space",
            "media-playback-start",
        )
        self.stop = self._add(
            menu,
            i18nc("@action:inmenu", "&Stop"),
            lambda: backend.command("stop"),
            icon="media-playback-stop",
        )
        self.previous = self._add(
            menu,
            i18nc("@action:inmenu", "P&revious"),
            lambda: backend.command("previous"),
            "Ctrl+Left",
            "media-skip-backward",
        )
        self.next = self._add(
            menu,
            i18nc("@action:inmenu", "&Next"),
            lambda: backend.command("next"),
            "Ctrl+Right",
            "media-skip-forward",
        )
        self._add(
            menu, i18nc("@action:inmenu", "Go &back 5 seconds"),
            lambda: window.controls().step_position(False),
            "Ctrl+Shift+Left", "media-seek-backward")
        self._add(
            menu, i18nc("@action:inmenu", "Go &forward 5 seconds"),
            lambda: window.controls().step_position(True),
            "Ctrl+Shift+Right", "media-seek-forward")
        menu.addSeparator()
        self._add(
            menu, i18nc("@action:inmenu", "&Increase volume"),
            lambda: window.controls().step_volume(1), "Ctrl+Up",
            "audio-volume-high")
        self._add(
            menu, i18nc("@action:inmenu", "&Decrease volume"),
            lambda: window.controls().step_volume(-1), "Ctrl+Down",
            "audio-volume-low")
        self.mute = self._add(
            menu, i18nc("@action:inmenu", "&Mute"),
            lambda: window.controls().toggle_mute(), "Ctrl+M",
            "audio-volume-muted")
        self.mute.setCheckable(True)
        menu.addSeparator()
        self.shuffle = self._add(
            menu, i18nc("@action:inmenu", "S&huffle"),
            lambda: backend.command("shuffle", self.shuffle.isChecked()),
            icon="media-playlist-shuffle")
        self.shuffle.setCheckable(True)
        repeat_menu = menu.addMenu(
            QIcon.fromTheme("media-playlist-repeat"),
            i18nc("@title:menu", "R&epeat"),
        )
        group = QActionGroup(window)
        self.repeat = {}
        for mode, text in ((REPEAT_NONE, i18nc("@action:inmenu", "&Off")),
                           (REPEAT_ALL, i18nc("@action:inmenu", "&All")),
                           (REPEAT_ONE, i18nc("@action:inmenu", "One &song"))):
            action = self._add(
                repeat_menu, text,
                lambda mode=mode: backend.command("repeat", mode))
            action.setCheckable(True)
            group.addAction(action)
            self.repeat[mode] = action
        menu.addSeparator()
        self.sleep_menu = SleepMenu(window.sleep_timer, menu)
        menu.addMenu(self.sleep_menu)
        self.sleep_button = SleepButton(window.sleep_timer, self.sleep_menu)
        window.statusBar().addPermanentWidget(self.sleep_button)

        menu = bar.addMenu(i18nc("@title:menu", "&Queue"))
        window.queue_editor.fill_main_menu(menu)
        menu.addAction(window.saved_queues.save_action)

        self.selection = bar.addMenu(i18nc("@title:menu", "&Selection"))
        # It depends on what is selected.
        window.fill_selection_menu(self.selection)
        self.selection.aboutToShow.connect(
            lambda: window.fill_selection_menu(self.selection))

        menu = bar.addMenu(i18nc("@title:menu", "&Go"))
        self.back = self._add(
            menu,
            i18nc("@action:inmenu", "&Back"),
            window.go_back,
            "Alt+Left",
            "go-previous",
        )
        self.back.setEnabled(False)
        self._add(
            menu,
            i18nc("@action:inmenu", "&Search"),
            window.focus_search,
            "Ctrl+F",
            "edit-find",
        )
        self.reload = self._add(
            menu, i18nc("@action:inmenu", "&Reload the list"),
            window.model.reload, QKeySequence.StandardKey.Refresh,
            "view-refresh")
        self.reload.setEnabled(False)
        menu.addSeparator()
        for name, label in window.section_labels.items():
            self._add(menu, label,
                      lambda name=name: window.go_to_section(name))

        menu = bar.addMenu(i18nc("@title:menu", "&History"))
        self.clear_played = self._add(
            menu,
            i18nc("@action:inmenu", "Clear &played songs"),
            lambda: window.clear_history(window.played),
            icon="edit-clear-history",
        )
        self.clear_searches = self._add(
            menu,
            i18nc("@action:inmenu", "Clear &searches"),
            lambda: window.clear_history(window.searches),
            icon="edit-clear-history",
        )

        menu = bar.addMenu(i18nc("@title:menu", "Se&ttings"))
        self.panel = self._add(
            menu, i18nc("@action:inmenu", "Show the song &panel"),
            lambda: window.show_panel(self.panel.isChecked()), "F9",
            "view-media-lyrics")
        self.panel.setCheckable(True)
        menu.addSeparator()
        self._add(
            menu,
            i18nc("@action:inmenu", "&Configure Koei…"),
            self._configure,
            QKeySequence.StandardKey.Preferences,
            "configure",
        )

        menu = bar.addMenu(i18nc("@title:menu", "H&elp"))
        self._add(
            menu,
            i18nc("@action:inmenu", "Koei &Manual"),
            self._show_manual,
            QKeySequence.StandardKey.HelpContents,
            "help-contents",
        )
        menu.addSeparator()
        self._add(
            menu,
            i18nc("@action:inmenu", "&About Koei"),
            self._about,
            icon="help-about",
        )
        self._add(
            menu, i18nc("@action:inmenu", "About &Qt"), QApplication.aboutQt
        )

        for history, action in ((window.played, self.clear_played),
                                (window.searches, self.clear_searches)):
            action.setEnabled(bool(history.items))
            history.changed.connect(
                lambda history=history, action=action:
                action.setEnabled(bool(history.items)))
        backend.state_changed.connect(self._on_state)

    def _add(self, menu, text, function, shortcut=None, icon=""):
        action = QAction(QIcon.fromTheme(icon), text, self.window)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        # Without the "checked" argument of the signal.
        action.triggered.connect(lambda _checked=False: function())
        menu.addAction(action)
        return action

    def _on_state(self, state):
        playing = self.window.backend.is_playing()
        self.play.setText(
            i18nc("@action:inmenu", "&Pause")
            if playing
            else i18nc("@action:inmenu", "&Play")
        )
        self.play.setIcon(QIcon.fromTheme(
            "media-playback-pause" if playing else "media-playback-start"))
        self.mute.setChecked(not state["volume"])
        self.shuffle.setChecked(state["shuffle"])
        if state["repeat"] in self.repeat:
            self.repeat[state["repeat"]].setChecked(True)

    def _configure(self):
        dialog = SettingsDialog(
            self.window.played, self.window.searches, self.window.lyrics,
            self.window.tray, self.window.session, self.window.settings,
            self.window)
        dialog.exec()
        dialog.deleteLater()

    def _show_manual(self):
        if not self.manual:
            self.manual = ManualWindow(self.window)
        self.manual.show()
        self.manual.raise_()
        self.manual.activateWindow()

    def _about(self):
        QMessageBox.about(
            self.window,
            i18nc("@title:window", "About Koei"),
            "\n\n".join(
                (
                    f"{APP_TITLE} {__version__}",
                    i18nc(
                        "@info",
                        "Desktop player for Apple Music subscribers on Linux.",
                    ),
                    i18nc(
                        "@info",
                        "Independent project, not affiliated with Apple Inc.",
                    ),
                    "© 2026 Ignacio Serantes\nGPL-3.0-or-later\n"
                    "https://github.com/serantes/koei",
                )
            ),
        )

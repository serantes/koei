"""Menu bar of the main window."""

from PySide6.QtGui import QAction, QActionGroup, QIcon, QKeySequence
from PySide6.QtWidgets import QApplication, QMessageBox

from . import __version__
from .constants import APP_TITLE, REPEAT_ALL, REPEAT_NONE, REPEAT_ONE
from .i18n import i18n
from .settings_dialog import SettingsDialog


class Menus:
    """Creates the menus and keeps them in step with the player."""

    def __init__(self, window):
        self.window = window
        backend = window.backend
        bar = window.menuBar()

        menu = bar.addMenu(i18n("&File"))
        self._add(menu, i18n("Apple &website"), window.show_web,
                  icon="internet-services")
        menu.addSeparator()
        self.quit = self._add(
            menu, i18n("&Quit"), window.quit, "Ctrl+Q", "application-exit")

        menu = bar.addMenu(i18n("&Playback"))
        self.play = self._add(
            menu, i18n("&Play"), backend.toggle, "Ctrl+Space",
            "media-playback-start")
        self.stop = self._add(
            menu, i18n("&Stop"), lambda: backend.command("stop"),
            icon="media-playback-stop")
        self.previous = self._add(
            menu, i18n("P&revious"), lambda: backend.command("previous"),
            "Ctrl+Left", "media-skip-backward")
        self.next = self._add(
            menu, i18n("&Next"), lambda: backend.command("next"),
            "Ctrl+Right", "media-skip-forward")
        menu.addSeparator()
        self.shuffle = self._add(
            menu, i18n("S&huffle"),
            lambda: backend.command("shuffle", self.shuffle.isChecked()),
            icon="media-playlist-shuffle")
        self.shuffle.setCheckable(True)
        repeat_menu = menu.addMenu(
            QIcon.fromTheme("media-playlist-repeat"), i18n("R&epeat"))
        group = QActionGroup(window)
        self.repeat = {}
        for mode, text in ((REPEAT_NONE, i18n("&Off")),
                           (REPEAT_ALL, i18n("&All")),
                           (REPEAT_ONE, i18n("One &song"))):
            action = self._add(
                repeat_menu, text,
                lambda mode=mode: backend.command("repeat", mode))
            action.setCheckable(True)
            group.addAction(action)
            self.repeat[mode] = action

        window.queue_editor.fill_main_menu(bar.addMenu(i18n("&Queue")))

        menu = bar.addMenu(i18n("&Go"))
        self.back = self._add(
            menu, i18n("&Back"), window.go_back, "Alt+Left", "go-previous")
        self.back.setEnabled(False)
        self._add(menu, i18n("&Search"), window.focus_search, "Ctrl+F",
                  "edit-find")
        menu.addSeparator()
        for name, label in window.section_labels.items():
            self._add(menu, label,
                      lambda name=name: window.go_to_section(name))

        menu = bar.addMenu(i18n("&History"))
        self.clear_played = self._add(
            menu, i18n("Clear &played songs"), window.played.clear,
            icon="edit-clear-history")
        self.clear_searches = self._add(
            menu, i18n("Clear &searches"), window.searches.clear,
            icon="edit-clear-history")

        menu = bar.addMenu(i18n("Se&ttings"))
        self.panel = self._add(
            menu, i18n("Show the song &panel"),
            lambda: window.show_panel(self.panel.isChecked()), "F9",
            "view-media-lyrics")
        self.panel.setCheckable(True)
        menu.addSeparator()
        self._add(menu, i18n("&Configure Koei…"), self._configure,
                  QKeySequence.StandardKey.Preferences, "configure")

        menu = bar.addMenu(i18n("H&elp"))
        self._add(menu, i18n("&About Koei"), self._about, icon="help-about")
        self._add(menu, i18n("About &Qt"), QApplication.aboutQt)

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
        self.play.setText(i18n("&Pause") if playing else i18n("&Play"))
        self.play.setIcon(QIcon.fromTheme(
            "media-playback-pause" if playing else "media-playback-start"))
        self.shuffle.setChecked(state["shuffle"])
        if state["repeat"] in self.repeat:
            self.repeat[state["repeat"]].setChecked(True)

    def _configure(self):
        dialog = SettingsDialog(
            self.window.played, self.window.searches, self.window.lyrics,
            self.window.tray, self.window.session, self.window)
        dialog.exec()
        dialog.deleteLater()

    def _about(self):
        QMessageBox.about(self.window, i18n("About Koei"), "\n\n".join((
            f"{APP_TITLE} {__version__}",
            i18n("Desktop player for Apple Music subscribers on Linux."),
            i18n("Independent project, not affiliated with Apple Inc."),
            "© 2026 Ignacio Serantes\nGPL-3.0-or-later\n"
            "https://github.com/serantes/koei")))

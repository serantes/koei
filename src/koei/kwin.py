"""Notices from KWin of the windows that are minimized.

Wayland does not tell a program that its window has been minimized. Qt only
knows that it is not visible, which also happens in another virtual desktop or
when the screen is turned off. KWin does know it, and can run a script.
"""

import logging
from pathlib import Path

import dbus
import dbus.service
from PySide6.QtWidgets import QApplication

from .constants import APP_NAME

KWIN_NAME = "org.kde.KWin"
SCRIPTING_PATH = "/Scripting"
SCRIPTING_INTERFACE = "org.kde.kwin.Scripting"
SCRIPT_NAME = f"{APP_NAME}-minimized"
SCRIPT_PATH = Path(__file__).resolve().parent / "js" / "kwin.js"
OBJECT_PATH = "/io/github/serantes/koei"
INTERFACE = "io.github.serantes.koei"

logger = logging.getLogger(__name__)


class KWinWatcher(dbus.service.Object):
    """Runs the script while the program is open.

    It needs the name of the MPRIS service, to which the script calls.
    """

    def __init__(self, bus, window):
        super().__init__(bus, OBJECT_PATH)
        self.bus = bus
        self.window = window
        # It is called now, and again if KWin restarts and loses the script.
        self.watch = bus.watch_name_owner(KWIN_NAME, self._on_owner)

    def stop(self):
        """Remove the script."""
        self.watch.cancel()
        self.remove_from_connection()
        if self.bus.name_has_owner(KWIN_NAME):
            self._call("unloadScript", SCRIPT_NAME, ignore_reply=True)
            self.bus.flush()

    def _call(self, method, *args, **options):
        kwin = self.bus.get_object(
            KWIN_NAME, SCRIPTING_PATH, introspect=False)
        kwin.get_dbus_method(method, SCRIPTING_INTERFACE)(*args, **options)

    def _on_owner(self, owner):
        if owner:
            # The script of a previous run that did not end well.
            self._call("unloadScript", SCRIPT_NAME,
                       reply_handler=self._load, error_handler=self._on_error)

    def _load(self, _unloaded):
        self._call("loadScript", str(SCRIPT_PATH), SCRIPT_NAME,
                   reply_handler=self._run, error_handler=self._on_error)

    def _run(self, _script_id):
        # Not by its number, which KWin may give to several scripts. Those
        # that are already running are not affected.
        self._call("start", reply_handler=lambda: None,
                   error_handler=self._on_error)

    def _on_error(self, error):
        logger.warning("KWin will not tell when the window is minimized: %s",
                       error)

    @dbus.service.method(INTERFACE, "s")
    def Minimized(self, caption):
        """Receive the title of a window that has been minimized."""
        others = (window.windowTitle() for window
                  in QApplication.topLevelWidgets()
                  if window is not self.window)
        if not any(title and caption.startswith(title) for title in others):
            self.window.hide_in_tray()

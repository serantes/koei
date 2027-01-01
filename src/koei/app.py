"""Command line and start of the program."""

import argparse
import logging
import sys
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QLocale, QSettings, QTranslator
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from . import __version__
from .backend import Backend
from .chromium import WIDEVINE_LIBRARY, configure_chromium, find_widevine
from .constants import APP_NAME, APP_TITLE, ORGANIZATION, SETTINGS_NAME
from .i18n import i18nc
from .main_window import MainWindow
from .splash import SplashScreen
from .utils import read_cache_size

try:
    import dbus
    from dbus.mainloop.glib import DBusGMainLoop

    from .kwin import KWinWatcher
    from .mpris import Mpris, raise_running_instance
except ImportError:
    dbus = None

DEFAULT_URL = "https://music.apple.com/"
IMAGES_DIR = Path(__file__).resolve().parent / "images"

logger = logging.getLogger(__name__)


def parse_args(argv=None):
    """Return the command line options."""
    parser = argparse.ArgumentParser(
        prog=APP_NAME,
        description=i18nc(
            "@info:shell",
            "Desktop player for Apple Music subscribers on Linux.",
        ),
    )
    parser.add_argument(
        "--widevine-path",
        default="",
        help=i18nc(
            "@info:shell",
            "path to %1 (default: search for it)",
            WIDEVINE_LIBRARY,
        ),
    )
    parser.add_argument(
        "--url",
        default=DEFAULT_URL,
        help=i18nc(
            "@info:shell",
            "address of the web player (default: %1)",
            DEFAULT_URL,
        ),
    )
    parser.add_argument(
        "--user-agent",
        default="",
        help=i18nc(
            "@info:shell",
            "browser identification sent to the site (default: Qt's own)",
        ),
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help=i18nc(
            "@info:shell", "print the messages and requests of the web player"
        ),
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}")
    return parser.parse_args(argv)


def connect_bus():
    """Return a connection to the session bus, or None without MPRIS."""
    if dbus is None:
        logger.warning("MPRIS disabled: dbus-python is not installed")
        return None
    try:
        return dbus.SessionBus(mainloop=DBusGMainLoop())
    except dbus.exceptions.DBusException as error:
        logger.warning("MPRIS disabled: %s", error)
        return None


def main():
    """Start the player."""
    args = parse_args()
    logging.basicConfig(format="%(name)s: %(message)s")
    if args.debug:
        logging.getLogger(__package__).setLevel(logging.DEBUG)

    # Two processes cannot share the web session.
    bus = connect_bus()
    if bus and raise_running_instance(bus):
        return 0

    configure_chromium(args.widevine_path or find_widevine())
    app = QApplication(sys.argv[:1])
    app.setOrganizationName(ORGANIZATION)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setApplicationDisplayName(APP_TITLE)
    app.setDesktopFileName(APP_NAME)
    app.setWindowIcon(QIcon.fromTheme(
        APP_NAME, QIcon(str(IMAGES_DIR / "koei.png"))))
    app.setQuitOnLastWindowClosed(False)
    # Texts of Qt itself, such as the buttons of the dialogs.
    translator = QTranslator(app)
    if translator.load(
            QLocale(), "qtbase", "_",
            QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(translator)

    splash = SplashScreen(IMAGES_DIR / "splash.jpeg")
    splash.show_now()

    backend = Backend(
        args.url, args.user_agent, args.debug,
        read_cache_size(QSettings(ORGANIZATION, SETTINGS_NAME)))
    window = MainWindow(backend)
    mpris = Mpris(bus, backend, window, window.lyrics) if bus else None
    kwin = (KWinWatcher(bus, window)
            if bus and app.platformName() == "wayland" else None)
    splash.wait_for(backend.ready, window)
    exit_code = app.exec()

    if kwin:
        kwin.stop()
    if mpris:
        mpris.remove_from_connection()
    backend.blockSignals(True)
    backend.shutdown()
    return exit_code

"""Fixtures shared by the tests."""

import gc
import os
import tempfile

# Set before Qt, D-Bus and gettext read the environment.
_home = tempfile.TemporaryDirectory(prefix="koei-tests-")
for _name in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"):
    os.environ[_name] = os.path.join(_home.name, _name.lower())
os.environ["LANGUAGE"] = "en"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtCore import QObject, QSettings, Qt, Signal  # noqa: E402
from PySide6.QtGui import QWindow  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from koei import saved_queues, session  # noqa: E402
from koei.constants import (  # noqa: E402
    ORGANIZATION,
    SETTINGS_NAME,
    STATES_PLAYING,
)
from koei.discs import forget_discs  # noqa: E402
from koei.lyrics import store  # noqa: E402

# Some tests remove these folders, so they must never be those of the user.
# They are if something has imported the program before this file.
assert store.DATA_DIR.startswith(_home.name), store.DATA_DIR


def pytest_runtest_setup():
    """Destroy what the previous tests have left.

    Python could do it later in the thread of a server or of a task, where Qt
    cannot stop the timers of the objects, and the tests would crash.
    """
    gc.collect()
    if QApplication.instance():
        # Otherwise, Ctrl stays pressed after a shortcut.
        QTest.keyClick(QWindow(), Qt.Key.Key_Space)


def make_item(number, **changes):
    """Return a song as the bridge describes it."""
    return {
        "id": f"i.{number}", "type": "library-songs", "href": "",
        "title": f"Song {number}", "artist": "Artist", "album": "Album",
        "duration": 200, "artwork": "", "playable": True,
        "catalogId": str(number), "released": "", "disc": 1, "track": number,
        **changes}


def make_state(**changes):
    """Return a playback state as the bridge describes it."""
    return {
        "authorized": True, "previewOnly": False, "playback": 0,
        "position": 0, "duration": 0, "volume": 0.8, "shuffle": False,
        "repeat": 0, "canUndo": False, "canRedo": False,
        "stopsAfterSong": False, "item": None, **changes}


class FakeBackend(QObject):
    """Backend without a web page that records what it is asked for."""

    ready = Signal(bool)
    page_lost = Signal()
    trouble = Signal(str)
    state_changed = Signal(dict)
    queue_changed = Signal(object)
    restored = Signal(dict)
    support_checked = Signal(dict)
    failed = Signal(str)

    def __init__(self):
        super().__init__()
        self.has_player = True
        self.state = {}
        self.commands = []
        self.requests = []
        self.suggestion_requests = []
        self.writes = []
        # Lyrics of Apple Music, and the songs for which they are requested.
        self.ttml = ""
        self.lyrics_requests = []

    def is_playing(self):
        """Return whether music is playing."""
        return self.state.get("playback") in STATES_PLAYING

    def command(self, name, *args):
        """Record a command."""
        self.commands.append((name, *args))

    def toggle(self):
        """Record a change between play and pause."""
        self.command("toggle")

    def request(self, path, params, callback):
        """Record a request, whose callback the test calls."""
        self.requests.append((path, params, callback))

    def request_suggestions(self, term, callback):
        """Record a request, whose callback the test calls."""
        self.suggestion_requests.append((term, callback))

    def write(self, method, path, params, content, callback):
        """Record a change of the account, whose callback the test calls."""
        self.writes.append((method, path, params, content, callback))

    def request_lyrics(self, song_id, callback):
        """Answer with the lyrics, or with an error if there are none."""
        self.lyrics_requests.append(song_id)
        callback({"ttml": self.ttml} if self.ttml else {"error": "404"})

    def reply(self, items, following=""):
        """Answer the last request."""
        self.requests[-1][2]({"items": items, "next": following})

    def set_state(self, **changes):
        """Report a playback state."""
        self.state = make_state(**changes)
        self.state_changed.emit(self.state)


@pytest.fixture(autouse=True)
def settings():
    """Return the settings, which are empty at the start of each test."""
    settings = QSettings(ORGANIZATION, SETTINGS_NAME)
    assert settings.fileName().startswith(_home.name)
    settings.clear()
    # The tests that need the online services use fake ones.
    settings.setValue("lyrics/online", False)
    return settings


@pytest.fixture(autouse=True)
def no_known_discs():
    """Forget the albums with several discs of the previous tests."""
    forget_discs()


@pytest.fixture(autouse=True)
def session_path(monkeypatch, tmp_path):
    """Return the file of the session, which does not exist at the start."""
    path = tmp_path / "queue.json"
    monkeypatch.setattr(session, "session_path", lambda: path)
    return path


@pytest.fixture(autouse=True)
def saved_queues_path(monkeypatch, tmp_path):
    """Return the file of the saved queues, which does not exist yet."""
    path = tmp_path / "saved_queues.json"
    monkeypatch.setattr(saved_queues, "saved_queues_path", lambda: path)
    return path


@pytest.fixture
def confirm(monkeypatch):
    """Return the answer to the questions, and how many there have been."""
    confirm = {"answer": QMessageBox.StandardButton.Yes, "asked": 0}

    def question(*_args):
        confirm["asked"] += 1
        return confirm["answer"]

    monkeypatch.setattr(QMessageBox, "question", question)
    return confirm


@pytest.fixture
def backend(qapp):
    """Return a backend without a web page."""
    return FakeBackend()

"""Fixtures shared by the tests."""

import os
import tempfile

# Set before Qt, D-Bus and gettext read the environment.
_home = tempfile.TemporaryDirectory(prefix="koei-tests-")
for _name in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"):
    os.environ[_name] = os.path.join(_home.name, _name.lower())
os.environ["LANGUAGE"] = "en"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtCore import QObject, QSettings, Signal  # noqa: E402

from koei import saved_queues, session  # noqa: E402
from koei.constants import (  # noqa: E402
    ORGANIZATION,
    SETTINGS_NAME,
    STATES_PLAYING,
)
from koei.discs import forget_discs  # noqa: E402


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
        "repeat": 0, "item": None, **changes}


class FakeBackend(QObject):
    """Backend without a web page that records what it is asked for."""

    ready = Signal(bool)
    state_changed = Signal(dict)
    queue_changed = Signal(dict)
    support_checked = Signal(dict)
    failed = Signal(str)

    def __init__(self):
        super().__init__()
        self.state = {}
        self.commands = []
        self.requests = []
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
def backend(qapp):
    """Return a backend without a web page."""
    return FakeBackend()

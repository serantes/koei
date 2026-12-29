"""Tests of the MPRIS service on a private bus."""

import shutil
import subprocess
import sys

import pytest
from conftest import make_item
from PySide6.QtCore import QObject, Signal

dbus = pytest.importorskip("dbus")
if not shutil.which("dbus-daemon"):
    pytest.skip("dbus-daemon is not installed", allow_module_level=True)

from dbus.bus import BusConnection  # noqa: E402
from dbus.mainloop.glib import DBusGMainLoop  # noqa: E402

from koei.mpris import (  # noqa: E402
    PLAYER_INTERFACE,
    ROOT_INTERFACE,
    Mpris,
    raise_running_instance,
)


class FakeWindow:
    """Window that records the calls."""

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        """Return a function that records its name."""
        return lambda: self.calls.append(name)


class FakeLyrics(QObject):
    """Lyrics of the current song."""

    changed = Signal()
    text = ""


@pytest.fixture
def address():
    """Return the address of a private bus."""
    daemon = subprocess.Popen(
        ["dbus-daemon", "--session", "--nofork", "--print-address"],
        stdout=subprocess.PIPE, text=True)
    yield daemon.stdout.readline().strip()
    daemon.terminate()
    daemon.wait()
    daemon.stdout.close()


@pytest.fixture
def mpris(address, backend):
    """Return the service of a player that is stopped."""
    bus = BusConnection(address, mainloop=DBusGMainLoop())
    bus.set_exit_on_disconnect(False)
    assert not raise_running_instance(bus)
    service = Mpris(bus, backend, FakeWindow(), FakeLyrics())
    yield service
    service.remove_from_connection()
    # The name is released when its last reference goes, so before closing.
    service.name = service._name = None
    bus.close()


def test_properties(mpris, backend):
    """The properties describe the current song."""
    assert mpris.Get(PLAYER_INTERFACE, "PlaybackStatus") == "Stopped"
    backend.set_state(
        playback=2, item=make_item(1), position=10, duration=200, repeat=1)
    properties = mpris.GetAll(PLAYER_INTERFACE)
    assert properties["PlaybackStatus"] == "Playing"
    assert properties["LoopStatus"] == "Track"
    assert properties["Position"] == 10_000_000
    assert properties["Metadata"]["xesam:title"] == "Song 1"
    assert mpris.Get(ROOT_INTERFACE, "DesktopEntry") == "koei"
    with pytest.raises(dbus.exceptions.DBusException):
        mpris.Get(PLAYER_INTERFACE, "Unknown")


def test_lyrics(mpris, backend, monkeypatch):
    """The lyrics are in the metadata and are announced when they arrive."""
    announced, jumps = [], []
    monkeypatch.setattr(
        mpris, "PropertiesChanged",
        lambda _interface, changed, _invalidated: announced.append(changed))
    monkeypatch.setattr(mpris, "Seeked", jumps.append)
    backend.set_state(
        playback=2, item=make_item(1), position=100, duration=200)
    assert "xesam:asText" not in mpris.Get(PLAYER_INTERFACE, "Metadata")
    announced.clear()
    mpris.lyrics.text = "[00:01.00]One\r\n[00:02.00]Two\0"
    mpris.lyrics.changed.emit()
    mpris.lyrics.changed.emit()
    assert [list(changed) for changed in announced] == [["Metadata"]]
    text = "[00:01.00]One\n[00:02.00]Two"
    assert announced[0]["Metadata"]["xesam:asText"] == text
    assert mpris.Get(PLAYER_INTERFACE, "Metadata")["xesam:asText"] == text

    # The lyrics may announce the next song before the state does.
    def on_state(_state):
        mpris.lyrics.text = ""
        mpris.lyrics.changed.emit()

    backend.state_changed.disconnect(mpris._on_state)
    backend.state_changed.connect(on_state)
    backend.state_changed.connect(mpris._on_state)
    backend.set_state(item=make_item(2), position=0)
    assert "xesam:asText" not in announced[-1]["Metadata"]
    assert not jumps
    backend.set_state(item=make_item(2), position=50)
    assert jumps == [50_000_000]


def test_commands(mpris, backend):
    """The methods and properties control the player."""
    backend.set_state(
        playback=2, item=make_item(1), position=10, duration=200)
    mpris.Seek(5_000_000)
    mpris.Seek(500_000_000)
    mpris.SetPosition("/other", 1_000_000)
    mpris.SetPosition(mpris._track_id(), 1_000_000)
    mpris.Set(PLAYER_INTERFACE, "Volume", 3.0)
    mpris.Set(PLAYER_INTERFACE, "LoopStatus", "Playlist")
    assert backend.commands == [
        ("seek", 15), ("next",), ("seek", 1), ("volume", 1), ("repeat", 2)]


def test_second_instance_shows_the_first(qtbot, mpris, address):
    """Starting the player again raises the window already open."""
    code = (
        "import sys; from dbus.bus import BusConnection;"
        "from koei.mpris import raise_running_instance;"
        "sys.exit(not raise_running_instance(BusConnection(sys.argv[1])))")
    client = subprocess.Popen(
        [sys.executable, "-c", code, address],
        env={"PYTHONPATH": ":".join(sys.path)})
    qtbot.waitUntil(lambda: client.poll() is not None, timeout=10000)
    assert client.returncode == 0
    qtbot.waitUntil(lambda: "show_window" in mpris.window.calls)

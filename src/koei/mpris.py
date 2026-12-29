"""MPRIS service: control of the player from the desktop."""

import re

import dbus
import dbus.service
from PySide6.QtCore import QTimer

from .constants import (
    APP_NAME,
    APP_TITLE,
    REPEAT_ALL,
    REPEAT_NONE,
    REPEAT_ONE,
    STATE_PAUSED,
)
from .lyrics.text import normalize
from .utils import artwork_url

BUS_NAME = f"org.mpris.MediaPlayer2.{APP_NAME}"
OBJECT_PATH = "/org/mpris/MediaPlayer2"
ROOT_INTERFACE = "org.mpris.MediaPlayer2"
PLAYER_INTERFACE = f"{ROOT_INTERFACE}.Player"
COVER_SIZE = 600
LOOPS = {REPEAT_NONE: "None", REPEAT_ONE: "Track", REPEAT_ALL: "Playlist"}


def to_us(seconds):
    """Return seconds as the microseconds that MPRIS uses."""
    return dbus.Int64(round(seconds * 1_000_000))


def raise_running_instance(bus):
    """Show the window of a player already running; return if there is one."""
    if not bus.name_has_owner(BUS_NAME):
        return False
    player = bus.get_object(BUS_NAME, OBJECT_PATH, introspect=False)
    # Do not wait for the answer, in case the other player is blocked.
    player.Raise(dbus_interface=ROOT_INTERFACE, ignore_reply=True)
    bus.flush()
    return True


class Mpris(dbus.service.Object):
    """Publishes the player on a D-Bus connection."""

    def __init__(self, bus, backend, window, lyrics):
        self.backend = backend
        self.window = window
        self.lyrics = lyrics
        self.name = dbus.service.BusName(BUS_NAME, bus)
        super().__init__(self.name, OBJECT_PATH)
        self.last = self._player_properties()
        self.last_track = self._track_id()
        self.last_position = 0
        self.backend.state_changed.connect(self._on_state)
        self.lyrics.changed.connect(self._announce)

    def _track_id(self):
        item = self.backend.state.get("item")
        if not item:
            return "/org/mpris/MediaPlayer2/TrackList/NoTrack"
        safe_id = re.sub(r"\W", "_", item["id"], flags=re.ASCII)
        return f"/io/github/serantes/koei/track/{safe_id}"

    def _metadata(self):
        metadata = {"mpris:trackid": dbus.ObjectPath(self._track_id())}
        item = self.backend.state.get("item")
        if item:
            metadata["mpris:length"] = to_us(self.backend.state["duration"])
            metadata["xesam:title"] = item["title"]
            metadata["xesam:artist"] = dbus.Array(
                [item["artist"]], signature="s")
            metadata["xesam:album"] = item["album"]
            if item["artwork"]:
                metadata["mpris:artUrl"] = artwork_url(
                    item["artwork"], COVER_SIZE)
            # With their time marks, if any, so that others can follow them.
            text = normalize(self.lyrics.text)
            if text:
                metadata["xesam:asText"] = text
        return dbus.Dictionary(metadata, signature="sv")

    def _player_properties(self):
        state = self.backend.state
        has_item = bool(state.get("item"))
        if has_item and self.backend.is_playing():
            status = "Playing"
        elif state.get("playback") == STATE_PAUSED:
            status = "Paused"
        else:
            status = "Stopped"
        return {
            "PlaybackStatus": status,
            "LoopStatus": LOOPS.get(state.get("repeat"), "None"),
            "Shuffle": dbus.Boolean(state.get("shuffle", False)),
            "Volume": dbus.Double(state.get("volume") or 0),
            "Metadata": self._metadata(),
            "Rate": dbus.Double(1),
            "MinimumRate": dbus.Double(1),
            "MaximumRate": dbus.Double(1),
            "CanGoNext": dbus.Boolean(has_item),
            "CanGoPrevious": dbus.Boolean(has_item),
            "CanPlay": dbus.Boolean(has_item),
            "CanPause": dbus.Boolean(has_item),
            "CanSeek": dbus.Boolean(has_item),
            "CanControl": dbus.Boolean(True),
        }

    def _announce(self):
        """Announce the properties that have changed."""
        properties = self._player_properties()
        changed = {name: value for name, value in properties.items()
                   if value != self.last[name]}
        self.last = properties
        if changed:
            self.PropertiesChanged(
                PLAYER_INTERFACE, dbus.Dictionary(changed, signature="sv"),
                dbus.Array([], signature="s"))

    def _on_state(self, state):
        self._announce()
        track = self._track_id()
        same_track = track == self.last_track
        self.last_track = track
        # State arrives about twice per second, so more is a jump.
        jump = state["position"] - self.last_position
        self.last_position = state["position"]
        if same_track and not -0.5 <= jump <= 2.5:
            self.Seeked(to_us(state["position"]))

    @dbus.service.method(dbus.PROPERTIES_IFACE, "ss", "v")
    def Get(self, interface, name):
        """Return one property."""
        properties = self.GetAll(interface)
        if name not in properties:
            raise dbus.exceptions.DBusException(
                f"Unknown property: {name}",
                name="org.freedesktop.DBus.Error.UnknownProperty")
        return properties[name]

    @dbus.service.method(dbus.PROPERTIES_IFACE, "s", "a{sv}")
    def GetAll(self, interface):
        """Return the properties of an interface."""
        if interface == PLAYER_INTERFACE:
            return {**self._player_properties(),
                    "Position": to_us(self.backend.state.get("position", 0))}
        if interface == ROOT_INTERFACE:
            return {
                "Identity": APP_TITLE,
                "DesktopEntry": APP_NAME,
                "CanQuit": dbus.Boolean(True),
                "CanRaise": dbus.Boolean(True),
                "HasTrackList": dbus.Boolean(False),
                "SupportedUriSchemes": dbus.Array([], signature="s"),
                "SupportedMimeTypes": dbus.Array([], signature="s"),
            }
        return dbus.Dictionary({}, signature="sv")

    @dbus.service.method(dbus.PROPERTIES_IFACE, "ssv")
    def Set(self, _interface, name, value):
        """Change the volume, shuffle or repeat mode."""
        if name == "Volume":
            self.backend.command("volume", min(max(float(value), 0), 1))
        elif name == "Shuffle":
            self.backend.command("shuffle", bool(value))
        elif name == "LoopStatus":
            for mode, label in LOOPS.items():
                if label == value:
                    self.backend.command("repeat", mode)

    @dbus.service.signal(dbus.PROPERTIES_IFACE, "sa{sv}as")
    def PropertiesChanged(self, interface, changed, invalidated):
        """Announce new property values."""

    @dbus.service.signal(PLAYER_INTERFACE, "x")
    def Seeked(self, position):
        """Announce a jump in the position."""

    @dbus.service.method(ROOT_INTERFACE)
    def Raise(self):
        """Show the main window."""
        self.window.show_window()

    @dbus.service.method(ROOT_INTERFACE)
    def Quit(self):
        """Close the player."""
        QTimer.singleShot(0, self.window.quit)

    @dbus.service.method(PLAYER_INTERFACE)
    def Next(self):
        """Go to the next song."""
        self.backend.command("next")

    @dbus.service.method(PLAYER_INTERFACE)
    def Previous(self):
        """Go to the previous song."""
        self.backend.command("previous")

    @dbus.service.method(PLAYER_INTERFACE)
    def Play(self):
        """Start playback."""
        self.backend.command("play")

    @dbus.service.method(PLAYER_INTERFACE)
    def Pause(self):
        """Pause playback."""
        self.backend.command("pause")

    @dbus.service.method(PLAYER_INTERFACE)
    def PlayPause(self):
        """Play or pause."""
        self.backend.toggle()

    @dbus.service.method(PLAYER_INTERFACE)
    def Stop(self):
        """Stop playback."""
        self.backend.command("stop")

    @dbus.service.method(PLAYER_INTERFACE, "x")
    def Seek(self, offset):
        """Move by an offset in microseconds."""
        position = self.backend.state.get("position", 0) + offset / 1_000_000
        if position > self.backend.state.get("duration", 0):
            self.backend.command("next")
        else:
            self.backend.command("seek", max(position, 0))

    @dbus.service.method(PLAYER_INTERFACE, "ox")
    def SetPosition(self, track_id, position):
        """Move to a position of the current song."""
        seconds = position / 1_000_000
        if (track_id == self._track_id()
                and 0 <= seconds <= self.backend.state.get("duration", 0)):
            self.backend.command("seek", seconds)

"""Tests of the functions that need no window."""

import os

import pytest

from koei import chromium, i18n
from koei.app import parse_args
from koei.constants import CACHE_SETTING
from koei.lyrics import store
from koei.utils import (
    artwork_url,
    format_time,
    join_details,
    read_cache_size,
)


@pytest.mark.parametrize(("seconds", "text"), [
    (None, "0:00"), (0, "0:00"), (65.9, "1:05"), (3661, "1:01:01")])
def test_format_time(seconds, text):
    """Hours only appear when they are needed."""
    assert format_time(seconds) == text


def test_artwork_url():
    """The size and format replace the placeholders of the template."""
    assert artwork_url("https://x/{w}x{h}{c}.{f}", 88) == "https://x/88x88bb.jpg"
    assert artwork_url(None, 88) == ""


def test_join_details():
    """Empty fields leave no separator, and albums show their year."""
    song = {"type": "songs", "artist": "A", "album": "B"}
    assert join_details(song) == "A · B"
    assert join_details({**song, "album": ""}) == "A"
    album = {**song, "type": "albums", "album": "", "released": "1997-05-21"}
    assert join_details(album) == "A · 1997"


@pytest.mark.parametrize(("saved", "size"), [
    (None, 500), (800, 800), (0, 50), (10**9, 2000), ("x", 50)])
def test_read_cache_size(settings, saved, size):
    """A value that would not work is replaced by the nearest one."""
    if saved is not None:
        settings.setValue(CACHE_SETTING, saved)
    assert read_cache_size(settings) == size


def test_i18n_placeholders(monkeypatch):
    """Arguments fill the translated message and are not expanded again."""
    assert i18n.i18n("Error: %1", "100%1") == "Error: 100%1"


def test_find_widevine(monkeypatch, tmp_path):
    """The last version found is used, or nothing."""
    monkeypatch.setattr(
        chromium, "WIDEVINE_PATTERNS", (f"{tmp_path}/*/lib.so",))
    assert chromium.find_widevine() == ""
    for version in ("1", "2"):
        (tmp_path / version).mkdir()
        (tmp_path / version / "lib.so").touch()
    assert chromium.find_widevine() == f"{tmp_path}/2/lib.so"


def test_configure_chromium(monkeypatch):
    """The flags of the user are kept."""
    monkeypatch.setenv("QTWEBENGINE_CHROMIUM_FLAGS", "--mine")
    chromium.configure_chromium("/a b/lib.so")
    flags = os.environ["QTWEBENGINE_CHROMIUM_FLAGS"]
    assert flags.startswith("--mine ")
    assert '--widevine-path="/a b/lib.so"' in flags


def test_parse_args():
    """The default address is Apple's."""
    assert parse_args([]).url == "https://music.apple.com/"
    assert parse_args(["--debug"]).debug


def test_user_directories(settings):
    """The settings and the lyrics are in the folder of the organization."""
    assert settings.fileName() == os.path.join(
        os.environ["XDG_CONFIG_HOME"], "iserantes", "koei", "koei.conf")
    assert store.DATA_DIR == os.path.join(
        os.environ["XDG_DATA_HOME"], "iserantes", "koei")

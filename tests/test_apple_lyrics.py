"""Tests of the lyrics of Apple Music."""

import shutil

import pytest
from conftest import make_item
from PySide6.QtCore import QSettings

from koei import song_lyrics
from koei.constants import ORGANIZATION, SETTINGS_NAME
from koei.lyrics import online, store
from koei.lyrics.text import parse
from koei.lyrics.ttml import to_lrc
from koei.song_lyrics import APPLE_MUSIC, SongLyrics

TTML = """<tt xmlns="http://www.w3.org/ns/ttml"
 xmlns:ttm="http://www.w3.org/ns/ttml#metadata"><head><metadata>
<ttm:agent type="person"/></metadata></head><body><div>
<p begin="9.996" end="12">One &amp; <span ttm:role="x-bg"><span>two</span>
</span></p><p begin="1:02.5" end="1:04">Three</p></div>
<div><p begin="1:00:00.000" end="1:00:01">Four</p></div></body></tt>"""
PLAIN = "<tt><body><div><p>One</p><p>Two</p></div><div><p>Three</p></div>" \
    "</body></tt>"
OTHER = "[00:01.00]Other\n[00:03.00]Lyrics"


def test_ttml():
    """The times, the entities and the parts of the song are kept."""
    lrc = to_lrc(TTML)
    assert lrc == "[00:10.00]One & two\n[01:02.50]Three\n\n[60:00.00]Four"
    assert parse(lrc).times == [10, 62.5, 3600]
    assert parse(lrc).lines == ["One & two", "Three", "Four"]
    assert to_lrc(PLAIN) == "One\nTwo\n\nThree"
    assert to_lrc("<tt/>") == ""
    with pytest.raises(ValueError):
        to_lrc("<tt>")


@pytest.fixture
def asked(monkeypatch):
    """Replace the online services, and return what they are asked for."""
    monkeypatch.setattr(song_lyrics, "SEARCH_DELAY_MS", 0)
    asked = []

    def find_lyrics(song, choice=None):
        asked.append(song["title"])
        return OTHER, "LRCLIB"

    monkeypatch.setattr(online, "find_lyrics", find_lyrics)
    yield asked
    for folder in (store.LYRICS_DIR, store.CHOICES_DIR):
        shutil.rmtree(folder, ignore_errors=True)


@pytest.fixture
def start(qtbot, backend, asked):
    """Return a function that starts the lyrics as a new run would."""
    settings = QSettings(ORGANIZATION, SETTINGS_NAME)
    settings.setValue("lyrics/online", True)
    running = []

    def start(**changes):
        for previous in running:
            backend.state_changed.disconnect(previous._on_state)
        lyrics = SongLyrics(backend, settings, backend)
        running[:] = [lyrics]
        lyrics.set_active(True)
        backend.set_state(playback=2, item=make_item(1, **changes))
        qtbot.waitUntil(lambda: not (
            lyrics.search_timer.isActive() or lyrics.pending))
        assert not lyrics.searching
        return lyrics

    return start


def test_apple_comes_first(backend, asked, start):
    """The other services are not asked, and the lyrics are cached."""
    backend.ttml = TTML
    lyrics = start()
    assert lyrics.source == APPLE_MUSIC
    assert lyrics.lyrics.times == [10, 62.5, 3600]
    lyrics = start()
    assert lyrics.source == APPLE_MUSIC and lyrics.cached
    assert backend.lyrics_requests == ["1"] and not asked


@pytest.mark.parametrize("ttml", ["", "<tt/>", "<tt>"])
def test_without_apple(backend, asked, start, ttml):
    """The other services are asked if Apple Music has no lyrics."""
    backend.ttml = ttml
    assert start().source == "LRCLIB"
    assert backend.lyrics_requests == ["1"] and asked == ["Song 1"]


def test_catalog_id(backend, start):
    """Only the songs of the catalog can have lyrics in Apple Music."""
    start(id="123", catalogId="")
    assert backend.lyrics_requests == ["123"]
    start(id="i.abc", catalogId="", title="Uploaded")
    assert backend.lyrics_requests == ["123"]


def test_cached_lyrics_are_replaced(backend, asked, start):
    """The lyrics of Apple replace the older ones, unless they are restored."""
    start()
    backend.ttml = PLAIN
    assert start().source == "LRCLIB"  # It would lose the times.
    backend.ttml = TTML
    lyrics = start()
    assert lyrics.source == APPLE_MUSIC and lyrics.can_restore
    lyrics.restore()
    assert lyrics.source == "LRCLIB"
    count = len(backend.lyrics_requests)
    assert start().source == "LRCLIB"
    assert len(backend.lyrics_requests) == count
    assert asked == ["Song 1"]


def test_a_choice_is_respected(qtbot, backend, start):
    """Apple Music is not asked if the user has chosen another song."""
    backend.ttml = TTML
    lyrics = start()
    lyrics.save_choice(lyrics.song, {
        "source": "lrclib", "id": 7, "title": "Other", "artist": "Artist"})
    qtbot.waitUntil(lambda: lyrics.source == "LRCLIB")
    assert backend.lyrics_requests == ["1"]


def test_turned_off_while_asking(qtbot, monkeypatch, backend, asked, start):
    """Nothing is sent to the other services once they are turned off."""
    waiting = []
    monkeypatch.setattr(
        backend, "request_lyrics", lambda _id, reply: waiting.append(reply))
    lyrics = SongLyrics(
        backend, QSettings(ORGANIZATION, SETTINGS_NAME), backend)
    lyrics.set_active(True)
    backend.set_state(playback=2, item=make_item(1))
    qtbot.waitUntil(lambda: bool(waiting))
    lyrics.set_online(False)
    waiting[0]({"error": "404"})
    qtbot.wait(100)
    assert not asked and not lyrics.pending

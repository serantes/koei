"""Tests of the format, the search and the romanization of lyrics."""

import urllib.error

import pytest

from koei.lyrics import (
    japanese,
    korean,
    lmdb_database,
    online,
    romanizer,
    store,
    translator,
)
from koei.lyrics.text import is_japanese_or_korean, parse

SYNCED = "[00:01.00] One\n[00:03.50] Two"


def test_plain_lyrics():
    """Plain text keeps its lines, and stray marks are part of it."""
    lyrics = parse("One\r\n\r\n\r\n\r\nTwo [x]\n[00:01] Three\nFour\nFive\n")
    assert lyrics.lines == ["One", "", "Two [x]", "[00:01] Three", "Four",
                            "Five"]
    assert not lyrics.times and lyrics.line_at(5) == -1
    assert parse("").lines == []


def test_synced_lyrics():
    """Lines are sorted by time, and repeated or joined as needed."""
    lyrics = parse(
        "[ar:Someone]\n[00:10.5][00:01.00]Chorus\n[00:03]<00:03.10>Two\n"
        "[00:03]Dos\n[01:00:00.00]End\nof it")
    assert lyrics.lines == ["Chorus", "Two\nDos", "Chorus", "End\nof it"]
    assert lyrics.times == [1, 3, 10.5, 3600]
    assert [lyrics.line_at(time) for time in (0, 1, 2.9, 3, 9999)] == [
        -1, 0, 0, 1, 3]


def test_offset():
    """A positive offset makes the lyrics appear sooner."""
    assert parse(f"[offset:+500]\n{SYNCED}").times == [0.5, 3]


def test_romanize():
    """Only the lines in Japanese or Korean change."""
    assert romanizer.romanize(["今日は海へ", "Hello", "꽃잎"]) == [
        "kyou wa umi e", "Hello", "kkonnip"]
    assert is_japanese_or_korean("がむしゃら")
    assert not is_japanese_or_korean("你好 hello")
    assert japanese.is_japanese("カ") and korean.romanize("한국") == "hanguk"


def test_translate(monkeypatch):
    """Lines keep their places, and are sent once in short requests."""
    asked = []

    def ask(text, language):
        asked.append(text)
        return text.upper() + f" {language}"

    monkeypatch.setattr(translator, "_ask", ask)
    monkeypatch.setattr(translator, "MAX_TEXT", 8)
    texts = ["one", "", "two\nsix", "one", "four"]
    assert translator.translate(texts, "es") == [
        "ONE", "", "TWO es\nSIX es", "ONE", "FOUR es"]
    assert asked == ["one\ntwo", "six", "four"]
    monkeypatch.setattr(translator, "_ask", lambda *_: "a\nb\nc")
    with pytest.raises(online.SearchError, match="Google"):
        translator.translate(["one"], "es")


def test_too_many_requests(monkeypatch):
    """The service is left alone for a while, longer each time."""
    asked = []
    now = [1000]
    answer = [429]

    def ask(text, _language):
        asked.append(text)
        if answer[0] != 200:
            raise urllib.error.HTTPError("", answer[0], "", {}, None)
        return text

    def fails(text):
        with pytest.raises(online.SearchError, match=text):
            translator.translate(["one"], "es")

    monkeypatch.setattr(translator, "_ask", ask)
    monkeypatch.setattr(translator, "_pause", translator._Pause())
    monkeypatch.setattr(translator.time, "monotonic", lambda: now[0])
    fails("for 10 minutes")
    now[0] += 9 * 60
    fails("for 1 minute")
    assert len(asked) == 1
    now[0] += 60
    fails("for 20 minutes")
    now[0] += 20 * 60
    answer[0] = 200
    assert translator.translate(["one"], "es") == ["one"]
    answer[0] = 429
    fails("for 10 minutes")
    # Other errors do not prevent another try.
    now[0] += 10 * 60
    answer[0] = 500
    fails("500")
    fails("500")
    assert len(asked) == 6


def test_library_is_looked_for_once():
    """Each song reads several files of lyrics, and finding it is slow."""
    try:
        library = lmdb_database.load_library()
    except lmdb_database.DatabaseError:
        pytest.skip("The system does not have the LMDB library.")
    assert lmdb_database.load_library() is library


def test_store(tmp_path):
    """Each song keeps its lyrics until they are removed."""
    song = {"title": "T", "artists": "A", "album": "B"}
    folder = str(tmp_path / "lyrics")
    assert store.load_lyrics(song, folder) is None
    store.save_lyrics(song, "Words", folder)
    assert store.load_lyrics({**song, "title": "t"}, folder) == "Words"
    assert store.load_lyrics({**song, "album": "C"}, folder) is None
    store.save_lyrics(song, " \n", folder)
    assert store.load_lyrics(song, folder) is None


def test_written_and_found_lyrics(tmp_path):
    """Both are in the same folder, and removing one keeps the other."""
    song = {"title": "T", "artists": "A", "album": "B"}
    folder = str(tmp_path / "lyrics")
    found = {"current": {"text": "Found"}, "previous": None}
    store.save_found(song, found, folder)
    assert store.load_lyrics(song, folder) is None
    store.save_lyrics(song, "Mine", folder)
    assert store.load_found(song, folder) == found
    store.save_lyrics(song, "", folder)
    assert store.load_lyrics(song, folder) is None
    assert store.load_found(song, folder) == found


@pytest.fixture
def services(monkeypatch):
    """Replace the services; the test fills their answers by address."""
    answers = {}

    def download_json(url, **query):
        answer = answers.get(url.split("/api/")[1])
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(online, "download_json", download_json)
    return answers


def make_record(**changes):
    """Return a record of LRCLIB."""
    return {"id": 1, "trackName": "Song", "artistName": "Artist",
            "albumName": "Album", "duration": 100, "syncedLyrics": SYNCED,
            "plainLyrics": "One\nTwo", **changes}


SONG = {"title": "Song (Live)", "artists": "Artist", "album": "",
        "length": 100}


def test_find_lyrics(services):
    """Lyrics with the right length are used with their times."""
    services["get"] = make_record()
    assert online.find_lyrics(SONG) == (SYNCED, "LRCLIB")
    services["get"] = make_record(duration=110)
    services["search"] = []
    services["search/get"] = {"code": 200, "result": {}}
    assert online.find_lyrics(SONG) == ("One\nTwo", "LRCLIB")


def test_find_lyrics_in_the_second_service(services):
    """NetEase is asked if LRCLIB fails, and its credits are removed."""
    services["get"] = OSError("offline")
    services["search/get"] = {"code": 200, "result": {"songs": [{
        "id": 7, "name": "Song", "duration": 100000,
        "artists": [{"name": "Artist"}]}]}}
    services["song/lyric"] = {
        "code": 200, "lrc": {"lyric": "[00:00.00]作词 : X\n" + SYNCED}}
    lyrics, source = online.find_lyrics(SONG)
    assert source == "NetEase" and parse(lyrics).lines == ["One", "Two"]
    services["search/get"] = OSError("offline")
    with pytest.raises(online.SearchError, match="LRCLIB: offline"):
        online.find_lyrics(SONG)


def test_search_songs(services):
    """Every service gives its songs, and the errors are not hidden."""
    services["search"] = [make_record(), make_record(id=2, albumName="Other")]
    services["search/get"] = OSError("offline")
    songs, errors = online.search_songs("artist song")
    assert [(song["source"], song["id"], song["synced"]) for song in songs
            ] == [("lrclib", 1, True)]
    assert errors == ["NetEase: offline"]


def test_chosen_song(services):
    """The chosen song is used even if its length is another one."""
    services["get/5"] = make_record(duration=500)
    choice = {"source": "lrclib", "id": 5}
    assert online.find_lyrics(SONG, choice=choice) == (SYNCED, "LRCLIB")

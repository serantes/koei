"""Tests of the panel of the song, its lyrics and the summary of the queue."""

import shutil

import pytest
from conftest import make_item
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest

from koei import song_lyrics
from koei.lyrics import online, store, translator
from koei.main_window import MainWindow
from koei.song_panel import DETAILS_TAB, LYRICS_TAB
from koei.utils import song_numbers
from koei.widgets import ItemDelegate

LRC = "[00:01.00]まだ知らない\n[00:03.00]この地球\n[00:09.00]End"


@pytest.fixture
def lyrics_found(monkeypatch, settings):
    """Turn the online search on, with fake services and no delays."""
    settings.setValue("lyrics/online", True)
    monkeypatch.setattr(song_lyrics, "SEARCH_DELAY_MS", 0)
    asked = []

    def find_lyrics(song, choice=None):
        asked.append((song["title"], song["artists"], choice))
        return LRC, "LRCLIB"

    monkeypatch.setattr(online, "find_lyrics", find_lyrics)
    yield asked
    for folder in (
            store.LYRICS_DIR, store.CHOICES_DIR, store.TRANSLATIONS_DIR):
        shutil.rmtree(folder, ignore_errors=True)


@pytest.fixture
def window(qtbot, backend, lyrics_found):
    """Return a visible window that plays a song with lyrics."""
    window = MainWindow(backend)
    qtbot.addWidget(window)
    window.show()
    window.panel.tabs.setCurrentIndex(LYRICS_TAB)
    backend.ready.emit(True)
    play(backend)
    qtbot.waitUntil(lambda: bool(window.panel.view.lines))
    return window


def play(backend, number=1, position=0, **changes):
    """Report that a song is playing."""
    backend.set_state(playback=2, position=position, duration=200, item={
        **make_item(number, type="song"), "genres": ["J-Pop"], **changes})


def test_synced_lyrics(window, backend):
    """The lyrics follow the song, and a click goes to a line."""
    panel = window.panel
    assert panel.source.full_text == "From LRCLIB"
    play(backend, position=3)
    assert panel.view.line == 1
    assert len(panel.view.extraSelections()) == 1
    block = panel.view.document().findBlockByNumber(2)
    rect = panel.view.document().documentLayout().blockBoundingRect(block)
    QTest.mouseClick(
        panel.view.viewport(), Qt.MouseButton.LeftButton,
        pos=QPoint(20, int(rect.center().y())
                   - panel.view.verticalScrollBar().value()))
    assert backend.commands[-1] == ("seek", 9)


def test_controls(window, backend):
    """The panel has the time left and replaces the bar."""
    play(backend, position=65)
    controls = window.panel.controls
    assert not controls.isVisible() and window.player.isVisible()
    window.panel.tabs.setCurrentIndex(DETAILS_TAB)
    assert controls.isVisible() and not window.panel.view.isVisible()
    assert controls.title.full_text == "Song 1"
    assert controls.elapsed.text() == "1:05"
    assert controls.total.text() == "-2:15"
    assert window.player.isHidden()
    controls.panel_button.click()
    assert window.panel.isHidden() and not window.player.isHidden()
    window.player.panel_button.click()
    assert not window.panel.isHidden()
    assert window.menus.panel.isChecked()


def test_volume_place(qtbot, window):
    """The volume takes a fifth of the row of the progress bar."""
    window.panel.tabs.setCurrentIndex(DETAILS_TAB)
    controls = window.panel.controls
    qtbot.waitUntil(lambda: controls.volume.x() > controls.position.width())
    position, volume = controls.position, controls.volume
    assert volume.y() == position.y()
    part = volume.width() / (volume.width() + position.width())
    assert part == pytest.approx(0.2, abs=0.01)


def test_hidden_panel_is_kept(qtbot, backend, lyrics_found, settings):
    """A hidden panel stays hidden, and searches for nothing."""
    settings.setValue("panel", False)
    window = MainWindow(backend)
    qtbot.addWidget(window)
    play(backend)
    qtbot.wait(100)
    assert window.panel.isHidden() and not lyrics_found


@pytest.fixture
def translations(monkeypatch):
    """Replace the translator, and return what it is asked for."""
    asked = []

    def translate(texts, language):
        asked.append(language)
        return [f"{language} {text}" for text in texts]

    monkeypatch.setattr(translator, "translate", translate)
    return asked


def test_romanize(qtbot, window):
    """The second option changes the letters and keeps the times."""
    button = window.panel.language_button
    action = button.menu().actions()[1]
    assert action.text() == "Romanize" and action.isEnabled()
    action.trigger()
    qtbot.waitUntil(lambda: window.panel.view.lines[1] == "kono chikyuu")
    assert window.lyrics.lyrics.times == [1, 3, 9]
    assert button.isChecked() and action.isChecked()
    button.click()
    assert window.panel.view.lines[1] == "この地球"
    assert not button.isChecked() and not action.isChecked()


def test_translate(qtbot, window, backend, translations):
    """The button translates to the language of the program or another."""
    panel = window.panel
    button = panel.language_button
    assert button.menu().actions()[0].text() == "Translate (English)"
    assert not translations
    button.click()
    assert panel.source.full_text == "Translating…"
    qtbot.waitUntil(lambda: panel.view.lines[2] == "en End")
    assert panel.source.full_text == "From LRCLIB"
    assert window.lyrics.lyrics.times == [1, 3, 9]
    window.lyrics.set_language("gl")
    assert button.menu().actions()[0].text() == "Translate (Galego)"
    qtbot.waitUntil(lambda: panel.view.lines[2] == "gl End")
    button.click()
    assert panel.view.lines[2] == "End"
    # It is not asked for again.
    button.click()
    assert panel.view.lines[2] == "gl End"
    assert translations == ["en", "gl"]
    panel.edit_action.trigger()
    assert panel.editor.edit.toPlainText() == LRC


def test_translation_is_kept(qtbot, window, backend, translations):
    """The next time, the translation is not asked for again."""
    window.panel.language_button.click()
    qtbot.waitUntil(lambda: window.panel.view.lines[2] == "en End")
    other = MainWindow(backend)
    qtbot.addWidget(other)
    play(backend)
    qtbot.waitUntil(lambda: other.panel.view.lines[-1:] == ["en End"])
    assert translations == ["en"]


def test_change_option_while_translating(qtbot, window, translations):
    """A translation that arrives late does not replace the other option."""
    translate, romanize = window.panel.language_button.menu().actions()
    translate.trigger()
    romanize.trigger()
    assert not translate.isChecked()
    qtbot.waitUntil(lambda: len(window.lyrics.adapted) == 2)
    assert window.panel.view.lines[1] == "kono chikyuu"


def test_failed_translation(qtbot, window, monkeypatch):
    """The user is told, and the original lyrics are still there."""
    def fail(_texts, _language):
        raise online.SearchError("Google: offline")

    monkeypatch.setattr(translator, "translate", fail)
    panel = window.panel
    panel.language_button.click()
    qtbot.waitUntil(lambda: "Google: offline" in panel.error.text())
    assert panel.view.lines[2] == "End"
    panel.language_button.click()
    assert panel.error.isHidden()


def test_previous_romanize_setting(qtbot, backend, settings):
    """Those who romanized the lyrics still do it."""
    settings.setValue("lyrics/romanized", True)
    window = MainWindow(backend)
    qtbot.addWidget(window)
    assert window.lyrics.mode == song_lyrics.ROMANIZE


def test_edit(qtbot, window, backend, lyrics_found):
    """The edited lyrics replace the others, for the song they belong to."""
    panel = window.panel
    panel.edit_action.trigger()
    editor = panel.editor
    assert panel.pages.currentWidget() is editor
    assert editor.edit.toPlainText() == LRC
    editor.edit.setPlainText("Mine")
    play(backend, 2)
    editor.save()
    assert panel.pages.currentWidget() is panel.lyrics_page
    qtbot.waitUntil(lambda: panel.view.lines[-1:] == ["End"])
    play(backend, 1)
    assert panel.view.lines == ["Mine"] and not panel.source.full_text
    panel.edit_action.trigger()
    editor.edit.setPlainText("")
    editor.save()
    assert panel.view.lines[-1:] == ["End"]


def test_search_button(window):
    """It searches or edits, and only edits without the online services."""
    panel = window.panel
    button = panel.search_button
    assert [action.text() for action in button.menu().actions()] == [
        "Search…", "Edit"]
    button.click()
    assert panel.pages.currentWidget() is panel.picker
    panel.picker.closed.emit()
    window.lyrics.set_online(False)
    assert button.text() == "Create" and not button.menu()
    button.click()
    assert panel.pages.currentWidget() is panel.editor
    panel.editor.closed.emit()
    window.lyrics.set_online(True)
    assert button.text() == "Search…" and button.menu()


def test_search(qtbot, window, monkeypatch, lyrics_found):
    """The chosen song is kept, and its title and artist are used."""
    found = {"source": "netease", "source_name": "NetEase", "id": 9,
             "title": "Other name", "artist": "Someone", "album": "",
             "length": 200, "synced": None}
    words = []
    monkeypatch.setattr(online, "search_songs", lambda text: (
        words.append(text) or ([found], ["LRCLIB: offline"])))
    panel = window.panel
    panel.search_button.click()
    picker = panel.picker
    qtbot.waitUntil(lambda: picker.list.topLevelItemCount() == 1)
    assert words == ["Artist Song 1"]
    assert "offline" in picker.error.text()
    picker._choose(picker.list.topLevelItem(0), 0)
    assert panel.pages.currentWidget() is panel.lyrics_page
    qtbot.waitUntil(lambda: len(lyrics_found) == 2)
    assert lyrics_found[-1] == ("Other name", "Someone", found)
    assert store.load_choice(window.lyrics.song) == found
    panel.search_button.click()
    assert picker.words.text() == "Someone Other name"
    picker.forget_button.click()
    assert store.load_choice(window.lyrics.song) is None


def test_failed_search(qtbot, backend, lyrics_found, monkeypatch):
    """The user is told why there are no lyrics."""
    def fail(_song, choice=None):
        raise online.SearchError("LRCLIB: offline")

    monkeypatch.setattr(online, "find_lyrics", fail)
    window = MainWindow(backend)
    qtbot.addWidget(window)
    play(backend)
    qtbot.waitUntil(lambda: "offline" in window.panel.message.text())
    assert window.lyrics.search_timer.isActive()


def test_details_and_copy(window):
    """The details of the song can be read and copied."""
    panel = window.panel
    panel.copy_button.click()
    assert QGuiApplication.clipboard().text().endswith("この地球\nEnd")
    panel.tabs.setCurrentIndex(DETAILS_TAB)
    assert "J-Pop" in panel.details_view.toPlainText()
    panel.copy_button.click()
    assert "Artist: Artist\n" in QGuiApplication.clipboard().text()


def test_queue_summary(window, backend):
    """The queue tells its songs and its length."""
    backend.queue_changed.emit({"position": 0, "items": [
        make_item(number, duration=1900.5) for number in range(2)]})
    assert window.queue_summary.isHidden()
    window.go_to_section("queue")
    assert window.queue_summary.text() == "2 songs · Duration: 1:03:21"
    window.go_to_section("songs")
    assert window.queue_summary.isHidden()


def test_song_numbers(window, monkeypatch):
    """The disc and the track are always seen, whatever the width."""
    assert song_numbers(make_item(3, disc=2)) == "Disc 2 · Track 03"
    assert song_numbers(make_item(12, disc=0)) == "Track 12"
    old = make_item(1)
    del old["disc"], old["track"]
    assert song_numbers(old) == ""
    drawn = []
    monkeypatch.setattr(ItemDelegate, "_draw_line", staticmethod(
        lambda _painter, _rect, text: drawn.append(text)))
    window.model.set_items([
        make_item(1), make_item(2, album="Long name " * 50)])
    window.list.viewport().grab()
    assert "Artist · Album · Track 01" in drawn
    assert any(text.endswith("… · Track 02") for text in drawn)


def test_disc_only_if_there_are_several(window, backend):
    """The first disc is shown once another of the album is known."""
    def shown():
        return ("Disc 1" in song_numbers(make_item(1)),
                "Disc" in window.panel.details_view.toPlainText())

    assert shown() == (False, False)
    other_album = make_item(2, disc=2, artwork="other")
    backend.queue_changed.emit({"position": 0, "items": [
        make_item(1), other_album]})
    play(backend)
    assert shown() == (False, False)
    backend.queue_changed.emit({"position": 0, "items": [
        make_item(1), make_item(2, disc=2, artist="Guest")]})
    play(backend)
    assert shown() == (True, True)

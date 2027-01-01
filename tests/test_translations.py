"""Tests of the translations and of the manual in each language."""

import gettext
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence

from koei import i18n, manual
from koei.lyrics.translator import LANGUAGES as TARGETS
from koei.main_window import MainWindow
from koei.manual import MANUAL_DIR, ManualWindow, manual_path

PO_DIR = Path(__file__).resolve().parent.parent / "po"
LANGUAGES = sorted(path.parent.name for path in PO_DIR.glob("*/koei.po"))

needs_msgfmt = pytest.mark.skipif(
    not shutil.which("msgfmt"), reason="GNU gettext is not installed")


@pytest.fixture
def catalog(tmp_path, monkeypatch, request):
    """Compile and use the catalog of a language."""
    path = tmp_path / "koei.mo"
    result = subprocess.run(
        ["msgfmt", "--check", "--statistics", "-o", path,
         PO_DIR / request.param / "koei.po"],
        capture_output=True, text=True, check=True,
        env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})
    assert "untranslated" not in result.stderr
    assert "fuzzy" not in result.stderr
    with path.open("rb") as file:
        catalog = gettext.GNUTranslations(file)
    monkeypatch.setattr(i18n, "_catalog", catalog)
    return catalog


def messages(catalog):
    """Return the messages of a catalog, in English and translated."""
    pairs = []
    for key, translation in catalog._catalog.items():
        text = key[0] if isinstance(key, tuple) else key
        if text:
            pairs.append((text.split("\x04")[-1], translation))
    return pairs


def plurals(catalog):
    """Return the messages of a catalog that depend on a number."""
    return {key[0].split("\x04")[-1] for key in catalog._catalog
            if isinstance(key, tuple)}


def headings(path):
    """Return the levels of the headings of a manual, in order."""
    return re.findall(r"^#+ ", path.read_text("utf-8"), re.MULTILINE)


def interface_names(path):
    """Return the texts of a manual that are in bold."""
    bold = re.findall(r"\*\*(.+?)\*\*", path.read_text("utf-8"), re.DOTALL)
    return {name for text in bold
            for name in " ".join(text.split()).split(" > ")}


def test_languages():
    """Spanish and Galician are available, each one with its manual."""
    assert LANGUAGES == ["es", "gl"]
    assert {"en", *LANGUAGES} <= TARGETS.keys()
    assert {path.stem for path in MANUAL_DIR.glob("*.md")} == {
        "en", *LANGUAGES}


@needs_msgfmt
@pytest.mark.parametrize("catalog", LANGUAGES, indirect=True)
def test_catalog(catalog):
    """Every message is translated, with the same placeholders."""
    numbered = plurals(catalog)
    for text, translation in messages(catalog):
        # The singular can leave out the number, as in "the first song".
        optional = {"%1"} if text in numbered else set()
        assert ({*re.findall(r"%\d", text)} - optional
                == {*re.findall(r"%\d", translation)} - optional), text
        assert text.count("&") == translation.count("&"), text


@needs_msgfmt
@pytest.mark.parametrize("catalog", LANGUAGES, indirect=True)
def test_manual_matches_the_interface(catalog):
    """The manual has the same sections and the names of the interface."""
    path = manual_path()
    assert path.stem == i18n.language() != "en"
    assert headings(path) == headings(MANUAL_DIR / "en.md")
    names = {text.replace("&", "") for _, text in messages(catalog)}
    assert interface_names(path) <= names


@needs_msgfmt
@pytest.mark.parametrize("catalog", ["es"], indirect=True)
def test_english_manual_matches_the_interface(catalog):
    """The names of the English manual are messages of the program."""
    names = {text.replace("&", "") for text, _ in messages(catalog)}
    assert interface_names(MANUAL_DIR / "en.md") <= names


@needs_msgfmt
@pytest.mark.parametrize(("catalog", "one", "several"), [
    ("es", "1 canción añadida a la cola", "2 canciones añadidas a la cola"),
    ("gl", "1 canción engadida á cola", "2 cancións engadidas á cola"),
], indirect=["catalog"])
def test_plurals(catalog, one, several):
    """The number chooses the form of the message."""
    for count, expected in ((1, one), (2, several)):
        assert i18n.i18ncp(
            "@info:status", "%1 song added to the queue",
            "%1 songs added to the queue", count) == expected


def test_unknown_language(monkeypatch):
    """The manual is in English if there is none in the language."""
    monkeypatch.setattr(manual, "language", lambda: "fr")
    assert manual_path().name == "en.md"


def test_manual_window(qtbot, backend):
    """The Help menu opens the manual, and its tree goes to each section."""
    window = MainWindow(backend)
    qtbot.addWidget(window)
    help_menu = next(action.menu() for action in window.menuBar().actions()
                     if action.text() == "H&elp")
    action = help_menu.actions()[0]
    assert action.text() == "Koei &Manual"
    assert not action.shortcut().isEmpty()
    assert action.shortcut() == QKeySequence("F1")
    action.trigger()
    manual_window = window.menus.manual
    assert isinstance(manual_window, ManualWindow)
    assert manual_window.isVisible()
    sections = manual_window.sections
    assert sections.topLevelItemCount() == 1
    title = sections.topLevelItem(0)
    assert title.text(0) == "Koei Manual"
    assert title.isExpanded()
    levels = headings(MANUAL_DIR / "en.md")
    assert title.childCount() == levels.count("## ")
    inner = [title.child(row).childCount()
             for row in range(title.childCount())]
    assert sum(inner) == levels.count("### ") > 0
    bar = manual_window.text.verticalScrollBar()
    sections.setCurrentItem(title.child(3))
    first = bar.value()
    sections.setCurrentItem(title.child(8))
    assert bar.value() > first > 0
    # Only one window is opened.
    action.trigger()
    assert window.menus.manual is manual_window


@needs_msgfmt
@pytest.mark.parametrize("catalog", LANGUAGES, indirect=True)
def test_manual_search(qtbot, catalog):
    """Enter goes to each match, whatever its accents, and starts again."""
    window = ManualWindow()
    qtbot.addWidget(window)
    window.show()
    qtbot.waitUntil(lambda: window.focusWidget() is window.search)
    total = window.text.document().toPlainText().lower().count("álbum")
    assert total > 2

    def match():
        cursor = window.text.textCursor()
        assert cursor.selectedText().lower() == "álbum"
        assert window.text.viewport().rect().contains(
            window.text.cursorRect())
        return cursor.selectionStart()

    def press_enter():
        qtbot.keyClick(window.search, Qt.Key.Key_Return)
        return match()

    qtbot.keyClicks(window.search, "ALBUM")
    found = [press_enter() for _ in range(total)]
    assert found == sorted(set(found))
    assert press_enter() == found[0]
    window.find_previous()
    assert match() == found[-1]
    window.find_previous()
    assert match() == found[-2]
    # What is not in the manual does not move it.
    window.search.setText("no such text")
    window.find_next()
    assert match() == found[-2]
    # The search goes on from the section that is chosen.
    title = window.sections.topLevelItem(0)
    section = title.child(title.childCount() // 2)
    window.sections.setCurrentItem(section)
    assert window.text.textCursor().block().text() == section.text(0)
    start = window.text.textCursor().position()
    window.search.setText("album")
    assert press_enter() == min(
        position for position in found if position >= start)

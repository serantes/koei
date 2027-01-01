"""Tests of how the words of the searches are compared."""

import pytest
from conftest import make_item

from koei.search import ALBUM_ARTIST, SearchFilter, is_artist, matches


@pytest.mark.parametrize(("term", "text"), [
    ("guns and roses", "Guns N’ Roses"), ("acdc", "AC/DC"),
    ("ac dc", "ACDC"), ("1989 taylors version", "1989 (Taylor's Version)"),
    ("trentemøller", "Trentemoller"), ("trentemoller", "Trentemøller"),
    ("simon & garfunkel", "Simon and Garfunkel"),
    ("simon y garfunkel", "Simon & Garfunkel"), ("rem", "R.E.M."),
    ("r.e.m.", "REM"), ("jay z", "JAŸ-Z"), ("jayz", "JAY-Z"),
    ("p!nk", "P!nk"), ("pink", "P!nk"), ("kesha", "Ke$ha"),
    ("help!", "Help"), ("dont stop", "Don´t Stop"), ("!!!", "!!! (Chk)"),
    ("planeta", "Los Planetas"), ("and", "Rock and Roll"),
    ("夜に駆ける", "夜に駆ける (Live)"), ("strasse", "Straße")])
def test_same_words(term, text):
    """The differences in how the names are written do not matter."""
    assert matches(term, text)


@pytest.mark.parametrize(("term", "text"), [
    ("heart", "The Art"), ("acdc", "AC"), ("creep", "Crep"),
    ("bohemian rapsody", "Bohemian Rhapsody"), ("and", "Rock & Roll"),
    ("!!!", "Help")])
def test_other_words(term, text):
    """Something else is not accepted."""
    assert not matches(term, text)


def test_words_in_several_texts():
    """Each word can be in a different text, but not split between them."""
    assert matches("creep radiohead", "Creep", "Radiohead")
    assert not matches("acdc", "AC", "DC")


@pytest.mark.parametrize(("term", "name", "expected"), [
    ("los planetas", "Los Planetas", True), ("maria", "Maria Becerra", True),
    ("chaikovski", "Pyotr Ilyich Tchaikovsky", True),
    ("led zepelin", "Led Zeppelin", True), ("puff daddy", "Diddy", True),
    ("mozart karajan", "Wolfgang Amadeus Mozart", False)])
def test_is_artist(term, name, expected):
    """The artist has all the words, or none if it is another name."""
    assert is_artist(term, name) == expected


def test_search_filter():
    """Each type of search looks at different fields."""
    song = make_item(
        1, title="Lacrimosa", artist="Karajan", album="Great Works",
        composer="Wolfgang Amadeus Mozart", albumArtist="Vienna")
    for term, accepted in (
            ("mozart lacrimosa", True), ("vienna", True),
            ("great works", False), ("requiem", False)):
        assert SearchFilter("songs", term)(song) == accepted
    album = make_item(2, title="Requiem", artist="Karajan", album="")
    assert SearchFilter("albums", "requiem karajan")(album)
    assert not SearchFilter("albums", "karajan")(album)
    assert SearchFilter(ALBUM_ARTIST, "karajan")(album)
    assert not SearchFilter(ALBUM_ARTIST, "requiem")(album)


@pytest.mark.parametrize(("term", "title", "expected"), [
    ("bohemian rapsody", "Bohemian Rhapsody", True),
    ("queen rapsody", "Bohemian Rhapsody", True),
    ("queen bohemian opera", "Bohemian Rhapsody", False),
    ("yoru ni kakeru", "夜に駆ける", True), ("夜に駆ける", "Yoru", True),
    ("one", "Once", False), ("bohemian song", "Bohemian Rhapsody", False),
    # There is nothing missing, so it is there because of its album.
    ("opera", "Bohemian Rhapsody", False)])
def test_variant(term, title, expected):
    """Apple finds other spellings, and titles in their own script."""
    song = make_item(1, title=title, artist="Queen", album="At the Opera")
    assert SearchFilter("songs", term).is_variant(song) == expected

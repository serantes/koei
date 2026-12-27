"""Revised Romanization of Korean, the official system of South Korea.

Each character is a syllable made of an initial consonant, a vowel and an
optional final consonant. The words are romanized as they are pronounced, so
the consonants on both sides of a syllable boundary change each other.
"""

import re
from typing import NamedTuple

FIRST_SYLLABLE = 0xAC00
VOWEL_COUNT = 21
FINAL_COUNT = 28

WORD_PATTERN = re.compile("[가-힣]+")

VOWELS = (
    "a ae ya yae eo e yeo ye o wa wae oe yo u wo we wi yu eu ui i"
).split()
FINALS = (
    "", "ㄱ", "ㄲ", "ㄱㅅ", "ㄴ", "ㄴㅈ", "ㄴㅎ", "ㄷ", "ㄹ", "ㄹㄱ", "ㄹㅁ",
    "ㄹㅂ", "ㄹㅅ", "ㄹㅌ", "ㄹㅍ", "ㄹㅎ", "ㅁ", "ㅂ", "ㅂㅅ", "ㅅ", "ㅆ",
    "ㅇ", "ㅈ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ",
)

INITIAL_LETTERS = {
    "ㄱ": "g", "ㄲ": "kk", "ㄴ": "n", "ㄷ": "d", "ㄸ": "tt", "ㄹ": "r",
    "ㅁ": "m", "ㅂ": "b", "ㅃ": "pp", "ㅅ": "s", "ㅆ": "ss", "ㅇ": "",
    "ㅈ": "j", "ㅉ": "jj", "ㅊ": "ch", "ㅋ": "k", "ㅌ": "t", "ㅍ": "p",
    "ㅎ": "h",
}
FINAL_LETTERS = {
    "": "", "ㄱ": "k", "ㄴ": "n", "ㄷ": "t", "ㄹ": "l", "ㅁ": "m", "ㅂ": "p",
    "ㅇ": "ng",
}

INITIALS = tuple(INITIAL_LETTERS)

# Sound of the final consonants when they are not joined to the next syllable
FINAL_SOUNDS = {
    "ㄲ": "ㄱ", "ㅋ": "ㄱ", "ㄱㅅ": "ㄱ", "ㄹㄱ": "ㄱ",
    "ㅅ": "ㄷ", "ㅆ": "ㄷ", "ㅈ": "ㄷ", "ㅊ": "ㄷ", "ㅌ": "ㄷ", "ㅎ": "ㄷ",
    "ㅍ": "ㅂ", "ㅂㅅ": "ㅂ", "ㄹㅍ": "ㅂ",
    "ㄴㅈ": "ㄴ", "ㄴㅎ": "ㄴ", "ㄹㅁ": "ㅁ",
    "ㄹㅂ": "ㄹ", "ㄹㅅ": "ㄹ", "ㄹㅌ": "ㄹ", "ㄹㅎ": "ㄹ",
}
ASPIRATED = {"ㄱ": "ㅋ", "ㄷ": "ㅌ", "ㅂ": "ㅍ", "ㅈ": "ㅊ"}
PALATALIZED = {"ㄷ": "ㅈ", "ㅌ": "ㅊ"}
NASALIZED = {"ㄱ": "ㅇ", "ㄷ": "ㄴ", "ㅂ": "ㅁ"}

# Compound words that get an additional sound, spelled as they are pronounced
PRONUNCIATIONS = {
    "꽃잎": "꼰닙", "나뭇잎": "나문닙", "풀잎": "풀립", "깻잎": "깬닙",
    "한여름": "한녀름", "첫여름": "천녀름", "눈요기": "눈뇨기",
}
PRONUNCIATION_PATTERN = re.compile("|".join(PRONUNCIATIONS))


class Syllable(NamedTuple):
    """Consonants and vowel of a syllable. The final can be a pair."""

    initial: str
    vowel: str
    final: str


def split_syllable(character):
    """Split a character into its consonants and its vowel."""
    code, final = divmod(ord(character) - FIRST_SYLLABLE, FINAL_COUNT)
    initial, vowel = divmod(code, VOWEL_COUNT)
    return Syllable(INITIALS[initial], VOWELS[vowel], FINALS[final])


def _join_syllables(final, initial, vowel):
    """Sound of the consonants on both sides of a syllable boundary."""
    before_i = vowel in ("i", "yeo")

    # The final "h" disappears, but it aspirates the consonant that follows
    if final.endswith("ㅎ"):
        if initial in ASPIRATED:
            return FINAL_SOUNDS.get(final[:-1], final[:-1]), ASPIRATED[initial]
        if initial in "ㅇㅅ":
            final = final[:-1]
        elif initial == "ㄴ" and final == "ㅎ":
            return "ㄴ", "ㄴ"

    # The initial "h" of the endings of the verbs, e.g. "hi", is joined to the
    # final consonant. The one of other words, e.g. "hada", is always written.
    if initial == "ㅎ" and before_i:
        sound = final[-1:]
        if sound == "ㄷ":
            return "", "ㅊ"
        if sound in ASPIRATED and sound:
            return FINAL_SOUNDS.get(final[:-1], final[:-1]), ASPIRATED[sound]

    # A syllable that starts with a vowel takes the final consonant
    if initial == "ㅇ" and final and final != "ㅇ":
        sound = final[-1]
        if before_i:
            sound = PALATALIZED.get(sound, sound)
        return final[:-1], sound

    if final == "ㄹㄱ" and initial == "ㄱ":
        return "ㄹ", "ㄱ"
    final = FINAL_SOUNDS.get(final, final)

    # Nasal and lateral consonants
    if initial == "ㄹ" and final in ("ㄱ", "ㄷ", "ㅂ", "ㅁ", "ㅇ"):
        initial = "ㄴ"
    if initial in "ㄴㅁ":
        final = NASALIZED.get(final, final)
    if (final, initial) in (("ㄴ", "ㄹ"), ("ㄹ", "ㄴ")):
        return "ㄹ", "ㄹ"
    return final, initial


def _romanize_word(match):
    word = PRONUNCIATION_PATTERN.sub(
        lambda compound: PRONUNCIATIONS[compound.group()], match.group()
    )
    syllables = [split_syllable(character) for character in word]
    latin = INITIAL_LETTERS[syllables[0].initial]
    for current, following in zip(syllables, syllables[1:]):
        final, initial = _join_syllables(
            current.final, following.initial, following.vowel
        )
        latin += current.vowel + FINAL_LETTERS[final]
        # The double "l" is the only one that is not written with its letters
        is_double_l = final == initial == "ㄹ"
        latin += "l" if is_double_l else INITIAL_LETTERS[initial]
    last = syllables[-1]
    return latin + last.vowel + FINAL_LETTERS[
        FINAL_SOUNDS.get(last.final, last.final)
    ]


def romanize(text):
    """Romanize the Korean parts of a text and leave the rest."""
    return WORD_PATTERN.sub(_romanize_word, text)

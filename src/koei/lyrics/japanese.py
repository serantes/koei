"""Romanization of Japanese in the Hepburn system.

Japanese has no spaces, and how a kanji is read depends on the word that it
belongs to. The text is split into words in the same way as MeCab does it:
among all the ways to split it with the words of a dictionary, the one with the
lowest cost is chosen. The dictionary, which comes from IPADIC, gives the cost
of each word, the cost of placing one word after another and the readings.
"""

import enum
import json
import math
import os
import re
import struct
from typing import NamedTuple

from . import lmdb_database

DICTIONARY_DIR = os.path.join(os.path.dirname(__file__), "dictionary")
CONNECTIONS_KEY = b"\0connections"
UNKNOWN_WORDS_KEY = b"\0unknown"
# Left context, right context, cost, kind of word and length of its reading.
# The reading comes next, with one byte per katakana character.
ENTRY = struct.Struct("<HHhBB")
KATAKANA_BLOCK = 0x30A0
MAX_WORD_LENGTH = 20
# It only has the characters that are used in Japan
KANJI_ENCODING = "cp932"

HIRAGANA = r"\u3041-\u3096\u309d\u309e"
KATAKANA = r"\u30a1-\u30fa\u30fc-\u30fe"
KANJI = r"\u3005-\u3007\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
NARROW_KATAKANA = r"\uff66-\uff9d"
KANA_PATTERN = re.compile(f"[{HIRAGANA}{KATAKANA}{NARROW_KATAKANA}]")
KANJI_PATTERN = re.compile(f"[{KANJI}]")
WORD_PATTERN = re.compile(f"[{HIRAGANA}{KATAKANA}{KANJI}]+")
# With the numbers that come before the words, which change how they are read
TEXT_PATTERN = re.compile(f"(?:[0-9]*{WORD_PATTERN.pattern})+")
NUMBER_PATTERN = re.compile("[0-9]+(?=[a-z])")
# Words that are not in the dictionary: characters that they have and longest
# length. Only the katakana ones, which are common, are always considered.
UNKNOWN_KATAKANA = "KATAKANA"
UNKNOWN_WORDS = {
    UNKNOWN_KATAKANA: re.compile(f"[{KATAKANA}]+"),
    "HIRAGANA": re.compile(f"[{HIRAGANA}]+"),
    "KANJI": re.compile(f"[{KANJI}]{{1,2}}"),
    "NUMERIC": re.compile("[0-9]+"),
}

HIRAGANA_TO_KATAKANA = {
    code: code + 0x60 for code in (*range(0x3041, 0x3097), 0x309D, 0x309E)
}


class Kind(enum.IntEnum):
    """How a word is written with the ones around it."""

    WORD = 0  # On its own
    PARTICLE = 1  # On its own, and it does not have suffixes
    INFLECTED = 2  # Verbs and adjectives, which can be followed by endings
    ENDING = 3  # Together with the verb or adjective that it follows
    COMPOUND = 4  # Verb or adjective that joins the verb that it follows
    SUFFIX = 5  # Together with the word that it follows
    PREFIX = 6  # Together with whatever comes next
    NUMBER = 7  # Together with other numbers


JOINED_KINDS = {
    *((kind, Kind.SUFFIX) for kind in Kind if kind != Kind.PARTICLE),
    *((Kind.PREFIX, kind) for kind in Kind),
    (Kind.INFLECTED, Kind.ENDING),
    (Kind.ENDING, Kind.ENDING),
    (Kind.COMPOUND, Kind.ENDING),
    (Kind.SUFFIX, Kind.ENDING),
    (Kind.INFLECTED, Kind.COMPOUND),
    (Kind.COMPOUND, Kind.COMPOUND),
    (Kind.NUMBER, Kind.NUMBER),
}

SYLLABLES = dict(zip(
    "ア イ ウ エ オ カ キ ク ケ コ ガ ギ グ ゲ ゴ サ シ ス セ ソ "
    "ザ ジ ズ ゼ ゾ タ チ ツ テ ト ダ ヂ ヅ デ ド ナ ニ ヌ ネ ノ "
    "ハ ヒ フ ヘ ホ バ ビ ブ ベ ボ パ ピ プ ペ ポ マ ミ ム メ モ "
    "ヤ ユ ヨ ラ リ ル レ ロ ワ ヰ ヱ ヲ ヴ ァ ィ ゥ ェ ォ ャ ュ "
    "ョ ヮ ヵ ヶ "
    "キャ キュ キョ ギャ ギュ ギョ シャ シュ シェ ショ ジャ ジュ ジェ ジョ "
    "チャ チュ チェ チョ ヂャ ヂュ ヂョ ニャ ニュ ニョ ヒャ ヒュ ヒョ "
    "ビャ ビュ ビョ ピャ ピュ ピョ ミャ ミュ ミョ リャ リュ リョ "
    "ファ フィ フェ フォ フュ ヴァ ヴィ ヴェ ヴォ ウィ ウェ ウォ "
    "ティ トゥ テュ ディ ドゥ デュ ツァ ツィ ツェ ツォ イェ "
    "クァ クィ クェ クォ グァ".split(),
    "a i u e o ka ki ku ke ko ga gi gu ge go sa shi su se so za ji zu ze zo "
    "ta chi tsu te to da ji zu de do na ni nu ne no ha hi fu he ho ba bi bu "
    "be bo pa pi pu pe po ma mi mu me mo ya yu yo ra ri ru re ro wa i e o vu "
    "a i u e o ya yu yo wa ka ke "
    "kya kyu kyo gya gyu gyo sha shu she sho ja ju je jo "
    "cha chu che cho ja ju jo nya nyu nyo hya hyu hyo "
    "bya byu byo pya pyu pyo mya myu myo rya ryu ryo "
    "fa fi fe fo fyu va vi ve vo wi we wo "
    "ti tu tyu di du dyu tsa tsi tse tso ye "
    "kwa kwi kwe kwo gwa".split(),
))


class Word(NamedTuple):
    """Word of the dictionary, or part of the text that is not there."""

    length: int
    left_context: int
    right_context: int
    cost: int
    kind: Kind
    reading: str


def is_japanese(text):
    """Tell Japanese from Chinese, which has kanji but not kana."""
    return KANA_PATTERN.search(text) is not None


def is_chinese(text):
    """Whether a text has no kana, but characters that are not Japanese."""
    if is_japanese(text):
        return False
    try:
        "".join(KANJI_PATTERN.findall(text)).encode(KANJI_ENCODING)
    except UnicodeEncodeError:
        return True
    return False


def kana_to_latin(kana):
    """Romanize a word written in katakana. Other characters are kept."""
    latin = ""
    doubled = False
    position = 0
    while position < len(kana):
        character = kana[position]
        if character == "ッ":
            doubled = True
            position += 1
            continue
        if character == "ー":
            # Long vowel
            latin += latin[-1:]
            position += 1
            continue
        if character == "ン":
            latin += "n"
            position += 1
            continue
        length = 2 if kana[position:position + 2] in SYLLABLES else 1
        syllable = SYLLABLES.get(kana[position:position + length], character)
        if doubled and syllable[0] not in "aiueo":
            latin += "t" if syllable.startswith("ch") else syllable[0]
        elif kana[position - 1:position] == "ン" and syllable[0] in "aiueoy":
            latin += "'"
        latin += syllable
        doubled = False
        position += length
    return latin


class Romanizer:
    """Romanizes text with the dictionary, for a ``with`` block."""

    def __init__(self, dictionary_dir=DICTIONARY_DIR):
        self._dictionary = lmdb_database.Database(
            dictionary_dir, lmdb_database.READ_ONLY | lmdb_database.NO_LOCK
        )

    def __enter__(self):
        """Open the database."""
        self._dictionary.__enter__()
        connections = self._dictionary.get(CONNECTIONS_KEY)
        self._connections = memoryview(connections).cast("h")
        self._context_count = math.isqrt(len(self._connections))
        self._unknown_words = json.loads(
            self._dictionary.get(UNKNOWN_WORDS_KEY)
        )
        return self

    def __exit__(self, *error):
        """Close the database."""
        self._dictionary.__exit__(*error)

    def romanize(self, text):
        """Romanize the Japanese parts of a text and leave the rest."""
        return TEXT_PATTERN.sub(self._romanize_match, text)

    def _romanize_match(self, match):
        latin = " ".join(self.split(match.group()))
        text = match.string
        if text[match.start() - 1:match.start()].isalnum():
            latin = " " + latin
        if text[match.end():match.end() + 1].isalnum():
            latin += " "
        return latin

    def split(self, text):
        """Romanized words of a text that has nothing but Japanese."""
        words = []
        previous_kind = None
        for word in self._cheapest_words(text):
            if (previous_kind, word.kind) in JOINED_KINDS:
                words[-1] += word.reading
            else:
                words.append(word.reading)
            previous_kind = word.kind
        return [
            NUMBER_PATTERN.sub(r"\g<0> ", kana_to_latin(word))
            for word in words
        ]

    def _cheapest_words(self, text):
        # Best way to reach each position of the text with every word that ends
        # there: total cost, right context, word and previous step
        steps = [[] for _ in range(len(text) + 1)]
        steps[0] = [(0, 0, None, None)]
        for start in range(len(text)):
            if not steps[start]:
                continue
            for word in self._words_at(text, start):
                steps[start + word.length].append(
                    self._best_step(steps[start], word)
                )
        end = Word(0, 0, 0, 0, Kind.WORD, "")
        step = self._best_step(steps[-1], end)[3]
        words = []
        while step[2]:
            words.append(step[2])
            step = step[3]
        return reversed(words)

    def _best_step(self, previous_steps, word):
        cost, previous = min(
            (
                (step[0] + self._connections[
                    step[1] * self._context_count + word.left_context
                ], step)
                for step in previous_steps
            ),
            key=lambda option: option[0],
        )
        return cost + word.cost, word.right_context, word, previous

    def _words_at(self, text, start):
        words = []
        for length in range(1, min(MAX_WORD_LENGTH, len(text) - start) + 1):
            surface = text[start:start + length]
            entries = self._dictionary.get(surface.encode())
            position = 0
            while entries and position < len(entries):
                *numbers, kind, reading_length = ENTRY.unpack_from(
                    entries, position
                )
                position += ENTRY.size
                reading = "".join(
                    chr(KATAKANA_BLOCK + code)
                    for code in entries[position:position + reading_length]
                )
                position += reading_length
                words.append(Word(length, *numbers, Kind(kind), reading))

        for script, pattern in UNKNOWN_WORDS.items():
            match = pattern.match(text, start)
            if match and (not words or script == UNKNOWN_KATAKANA):
                surface = match.group()
                words += [
                    Word(
                        len(surface), context, context, cost, Kind(kind),
                        surface.translate(HIRAGANA_TO_KATAKANA),
                    )
                    for context, cost, kind in self._unknown_words[script]
                ]
        return words

"""Romanization of lyrics in Japanese or Korean, also mixed with others."""

import re
import unicodedata

from . import japanese, korean

# Japanese punctuation, which does not need spaces around it
PUNCTUATION = str.maketrans({
    "、": ", ", "，": ", ", "。": ". ", "．": ". ", "！": "! ", "？": "? ",
    "：": ": ", "；": "; ", "・": " ", "〜": "~", "～": "~",
    "（": " (", "）": ") ", "「": " “", "」": "” ", "『": " “", "』": "” ",
    "【": " [", "】": "] ", "〈": " “", "〉": "” ", "《": " “", "》": "” ",
})
SPACES_PATTERN = re.compile(r"\s+")
SPACE_BEFORE_CLOSING_PATTERN = re.compile(r" (?=[,.!?:;)\]”~])")
SPACE_AFTER_OPENING_PATTERN = re.compile(r"(?<=[(\[“]) ")


def _romanize_line(line, dictionary):
    # The normalization converts wide letters and narrow kana to the usual ones
    text = unicodedata.normalize("NFKC", line.translate(PUNCTUATION))
    if not japanese.WORD_PATTERN.search(text):
        return line
    text = SPACES_PATTERN.sub(" ", dictionary.romanize(text)).strip()
    text = SPACE_BEFORE_CLOSING_PATTERN.sub("", text)
    return SPACE_AFTER_OPENING_PATTERN.sub("", text)


def _romanize_japanese(texts):
    lines = [line for text in texts for line in text.split("\n")]
    if not any(map(japanese.is_japanese, lines)):
        return texts
    # Some lyrics have a translation into Chinese next to each line. Then, the
    # lines without kana are taken for a part of it.
    has_chinese = any(map(japanese.is_chinese, lines))
    with japanese.Romanizer() as dictionary:
        return [
            "\n".join(
                line if has_chinese and not japanese.is_japanese(line)
                else _romanize_line(line, dictionary)
                for line in text.split("\n")
            )
            for text in texts
        ]


def romanize(texts):
    """Romanize a list of texts, which are parts of the same lyrics.

    The lines that are neither in Japanese nor in Korean do not change.
    """
    texts = [unicodedata.normalize("NFC", text) for text in texts]
    return [korean.romanize(text) for text in _romanize_japanese(texts)]

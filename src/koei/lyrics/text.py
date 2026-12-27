"""Turns the text of some lyrics into lines, with their times if it has them.

The text can be plain or in the LRC format, whose lines start with a
"[mm:ss.xx]" mark. All the times are in seconds.
"""

import bisect
import re
from typing import NamedTuple

# Kana, also the narrow ones, and Korean letters. Texts that only have Chinese
# characters are not Japanese.
JAPANESE_OR_KOREAN = re.compile(
    "[\u3041-\u3096\u30a1-\u30fa\uff66-\uff9d\u1100-\u11ff\uac00-\ud7a3]")

# [hh:mm:ss.xx], [mm:ss], [mm:ss.xx] and [mm:ss:xx]
TIME_MARK = re.compile(
    r"\s*\[(?:(\d{1,2}):(?=\d{1,2}:\d{1,2}\.))?"
    r"(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")
# <mm:ss.xx>, the marks of each word in the enhanced LRC format.
WORD_MARK = re.compile(r"<\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?>")
# [ar:Artist], [offset:+250]...
ID_TAG = re.compile(
    r"\s*\[(ti|ar|al|au|by|lr|re|ve|tool|length|offset)\s*:(.*)\]\s*$", re.I)


class Lyrics(NamedTuple):
    """Lyrics ready to be shown.

    There is a time for each line, in order, or none if they have no marks.
    """

    lines: list[str]
    times: list[float]

    @property
    def text(self):
        """All the lines, as they are copied."""
        return "\n".join(self.lines).strip()

    def line_at(self, seconds):
        """Return the number of the line being sung, -1 before the first."""
        return bisect.bisect_right(self.times, seconds) - 1


def normalize(text):
    """Return a text with the usual line breaks and no extra blank ones."""
    text = re.sub("[\ufeff\0]", "", text)
    text = re.sub("\r\n?|[\u2028\u2029\v\f]", "\n", text)
    text = re.sub("[ \t\u00a0]+$", "", text, flags=re.M)
    return re.sub("\n{3,}", "\n\n", text).strip("\n")


def is_japanese_or_korean(text):
    """Return whether a text can be romanized."""
    return JAPANESE_OR_KOREAN.search(text) is not None


def _split_marks(line):
    """Return the times of a line and its text."""
    times = []
    while mark := TIME_MARK.match(line):
        hours, minutes, seconds, fraction = mark.groups()
        times.append(int(hours or 0) * 3600 + int(minutes) * 60
                     + int(seconds) + float(f"0.{fraction or 0}"))
        line = line[mark.end():]
    return times, WORD_MARK.sub("", line).strip()


def parse(source):
    """Return the Lyrics of a text."""
    plain, stripped, timed = [], [], []
    offset = marked = last_count = 0
    for line in normalize(source).split("\n"):
        tag = ID_TAG.match(line)
        if tag:
            if tag[1].lower() == "offset":
                value = re.match(r"\s*([+-]?\d+)", tag[2])
                offset = int(value[1]) / 1000 if value else 0
            continue
        times, text = _split_marks(line)
        plain.append(line)
        stripped.append(text)
        if times:
            marked += 1
            last_count = len(times)
            timed += [[time, text] for time in times]
        elif text and timed:
            # A line without its own mark belongs to the previous one.
            for item in timed[-last_count:]:
                item[1] = "\n".join(filter(None, (item[1], text)))

    # A few stray marks in a plain text are just part of the text.
    filled = sum(bool(line.strip()) for line in plain)
    is_lrc = marked > 0 and marked * 2 >= filled
    if not is_lrc or len({time for time, _text in timed}) < 2:
        lines = normalize("\n".join(stripped if is_lrc else plain))
        return Lyrics(lines.split("\n") if lines else [], [])

    # The lines with the same time are the translations of each other.
    merged = {}
    for time, text in sorted(timed, key=lambda item: item[0]):
        merged.setdefault(max(0, time - offset), []).append(text)
    return Lyrics(
        ["\n".join(filter(None, texts)) for texts in merged.values()],
        list(merged))

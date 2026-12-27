"""Turns the lyrics of Apple Music, which are TTML documents, into LRC."""

import re
from xml.etree import ElementTree


def _seconds(time):
    """Return the seconds of "12.345", "1:02.345" or "1:01:02.345"."""
    seconds = 0
    for part in time.removesuffix("s").split(":"):
        seconds = seconds * 60 + float(part)
    return seconds


def _mark(time):
    """Return the LRC mark of a time, in hundredths of a second."""
    minutes, hundredths = divmod(round(_seconds(time) * 100), 6000)
    return f"[{minutes:02}:{hundredths // 100:02}.{hundredths % 100:02}]"


def to_lrc(source):
    """Return the lyrics of a TTML document, or "" if there are none.

    The lines have a mark with their time, unless some of them has no time.
    The parts of the song are separated by blank lines.

    Raises:
        ValueError: The document is not valid.
    """
    try:
        root = ElementTree.fromstring(source)
    except ElementTree.ParseError as error:
        raise ValueError(f"invalid lyrics: {error}") from error
    parts = []
    for part in root.iterfind(".//{*}body/{*}div"):
        lines = [
            (line.get("begin"), re.sub(r"\s+", " ", "".join(line.itertext())))
            for line in part.iterfind(".//{*}p")]
        parts.append([(time, text.strip()) for time, text in lines
                      if text.strip()])
    timed = all(time for part in parts for time, _text in part)
    return "\n\n".join(
        "\n".join(_mark(time) + text if timed else text
                  for time, text in part)
        for part in parts if part)

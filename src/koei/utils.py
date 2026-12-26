"""Helpers to format the data of the songs."""

import re


def format_time(seconds):
    """Return seconds as m:ss or h:mm:ss."""
    minutes, seconds = divmod(int(seconds or 0), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}:{minutes:02}:{seconds:02}"
    return f"{minutes}:{seconds:02}"


def artwork_url(template, size):
    """Return the address of an artwork at the given size in pixels."""
    url = re.sub(r"\{w\}|\{h\}", str(size), template or "")
    return url.replace("{c}", "bb").replace("{f}", "jpg")


def join_details(item):
    """Return the artist and album of an item in one line."""
    return " · ".join(
        text for text in (item["artist"], item["album"]) if text)

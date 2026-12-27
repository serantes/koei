"""Albums with several discs, the only ones whose disc is shown.

Apple Music does not tell how many discs an album has. It is known when a song
of its second disc, or of a later one, has been seen.
"""

_albums = set()


def album_key(song):
    """Return what identifies the album of a song."""
    # Songs do not have the identifier of their album, and in a compilation
    # each one has its own artist, but all of them have the same artwork.
    return song["album"], song["artwork"]


def learn_discs(items):
    """Remember the albums of the songs that are not in the first disc."""
    # The songs of older histories have no disc.
    _albums.update(
        album_key(item) for item in items if item.get("disc", 0) > 1)


def shown_disc(song):
    """Return the number of the disc, or 0 if there seems to be only one."""
    disc = song.get("disc") or 0
    return disc if disc > 1 or album_key(song) in _albums else 0


def forget_discs():
    """Forget every album."""
    _albums.clear()

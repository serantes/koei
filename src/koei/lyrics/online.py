"""Search for lyrics in LRCLIB and NetEase.

The songs have the fields of store.SONG_FIELDS and "length", in seconds.

If the user has chosen a song of a service with search_songs(), its title and
its artist replace the ones of the song before searching, and the lyrics that
that service has for it are used without comparing anything.
"""

import concurrent.futures
import http.client
import json
import math
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

# It says nothing about the user.
USER_AGENT = "lyrics-search/1.0"
DOWNLOAD_TIMEOUT = 20
MAX_DOWNLOAD_SIZE = 20_000_000
SEARCH_ERRORS = (
    OSError, LookupError, TypeError, ValueError, http.client.HTTPException
)

ONLINE_LYRICS_SYNCED = "synced"
ONLINE_LYRICS_SOURCES = {
    "lrclib": "LRCLIB",
    "netease": "NetEase",
}
LRCLIB_URL = "https://lrclib.net/api"
NETEASE_URL = "https://music.163.com/api"
NETEASE_MAX_SONGS = 3
SEARCH_MAX_SONGS = 30
# Maximum difference in seconds with the length of the song: for its synced
# lyrics, and for those of a song whose title is not exactly the same.
ONLINE_LYRICS_LENGTH_GAP = 2
ONLINE_LYRICS_VERSION_GAP = 30
NO_LYRICS = (2, math.inf, "")
# NetEase mixes credits with the lyrics, such as "作词 : Name". They start with
# words about writing, arranging, producing, recording or playing the song.
LYRICS_CREDITS = re.compile(
    r"(?:(?:[作填][词詞]|[作编編]曲|[制製]作|[监監][制製]|出品|[发發]行|混音"
    r"|母[带帶]|[录錄]音|和[声聲音]|吉他|[贝貝]斯|[键鍵][盘盤])[^\s:：]{0,8}"
    r"|[词詞曲鼓]"
    r"|(?:lyrics?|lyricist|music|compos(?:ed|ers?)|written|writers?"
    r"|arrang(?:ed|ers?)|produc(?:ed|ers?)|mix(?:ed|ing)|master(?:ed|ing)"
    r"|op|sp|isrc)(?: by)?)\s*[:：]",
    re.I,
)
# What it says instead: "instrumental, enjoy it" or "no lyrics for now".
NO_LYRICS_NOTE = re.compile("纯音乐.*欣赏|暂无歌词")


class SearchError(Exception):
    """A search that could not be completed and can be repeated later."""


def download(url):
    """Return the contents of a URL."""
    if not url.startswith("https://"):
        raise ValueError(f"unexpected URL: {url[:100]}")
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT}
    )
    with urllib.request.urlopen(
        request, timeout=DOWNLOAD_TIMEOUT
    ) as response:
        return response.read(MAX_DOWNLOAD_SIZE)


def download_json(url, **query):
    """Return the answer of a web service, or None if it has nothing."""
    try:
        return json.loads(download(f"{url}?{urllib.parse.urlencode(query)}"))
    except urllib.error.HTTPError as exc:
        if exc.code in (400, 404):
            exc.close()
            return None
        raise


def describe_error(name, exc):
    """Return the message for the user about a service that has failed."""
    if isinstance(exc, (LookupError, TypeError)):
        exc = "unexpected answer"
    elif not isinstance(exc, urllib.error.HTTPError):
        exc = getattr(exc, "reason", exc)
    return f"{name}: {exc}"


def clean_lyrics(text):
    """Normalize the line breaks and remove what is not valid text."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\0", "")
    return text.encode("utf-8", "replace").decode("utf-8").strip()


def drop_credits(text):
    """Remove the credits that NetEase mixes with the lyrics."""
    lines = []
    for line in clean_lyrics(text).splitlines():
        words = re.sub(r"^(\[[^\]]*\]\s*)+", "", line)
        # Some credits are JSON objects.
        if not LYRICS_CREDITS.match(words) and not line.startswith('{"t":'):
            lines.append(line)
    return "\n".join(lines).strip()


def sort_lrc(text):
    """Return only the lines with timestamps, in order and with one each."""
    stamp = r"\[(\d+):(\d+(?:\.\d+)?)\]"
    lines = []
    for line in text.splitlines():
        match = re.match(rf"((?:{stamp}\s*)+)(.*)", line)
        # A line that the song repeats may have several timestamps.
        for minutes, seconds in re.findall(stamp, match[1] if match else ""):
            moment = int(minutes) * 60 + float(seconds)
            lines.append((moment, f"[{minutes}:{seconds}]{match[4]}"))
    lines.sort(key=lambda item: item[0])
    return "\n".join(line for _, line in lines)


def short_title(title):
    """Remove notes such as "(Remastered)", "[feat. X]" or " - Live"."""
    short = re.sub(r"\s*(\(.*?\)|\[.*?\]|\s-\s.*$)", "", title)
    return short.strip() or title


def split_words(text):
    """Return the words of a text without case, accents or punctuation."""
    text = unicodedata.normalize("NFKD", text.casefold())
    return re.findall(r"\w+", re.sub(r"['’\u0300-\u036f]", "", text))


def is_same_artist(name, artist):
    """Tell whether two names of artists match.

    One of them may include more artists than the other.
    """
    names, artists = set(split_words(name)), set(split_words(artist))
    return bool(names and artists) and (names <= artists or artists <= names)


def get_length_gap(record, seconds):
    """Return the difference between two lengths, 0 if it does not matter."""
    gap = abs(float(record.get("duration") or math.inf) - seconds)
    return gap if gap > ONLINE_LYRICS_LENGTH_GAP else 0


def is_same_song(record, title, seconds):
    """Tell whether a search result is the song, maybe another version."""
    name = str(record.get("trackName") or "")
    if split_words(name) == split_words(title):
        return True
    name, title = short_title(name), short_title(title)
    return split_words(name) == split_words(title) and (
        get_length_gap(record, seconds) <= ONLINE_LYRICS_VERSION_GAP
    )


def find_lyrics(song, mode=ONLINE_LYRICS_SYNCED,
                sources=tuple(ONLINE_LYRICS_SOURCES), choice=None):
    """Return the lyrics of a song and the name of their source, or None twice.

    A source is only asked if the previous ones do not have any lyrics. The
    mode is ONLINE_LYRICS_SYNCED to prefer the lyrics with timestamps.
    """
    errors = []
    if choice and choice["source"] in ONLINE_LYRICS_SOURCES:
        name = ONLINE_LYRICS_SOURCES[choice["source"]]
        try:
            lyrics = _get_chosen_lyrics(choice, mode)
        except SEARCH_ERRORS as exc:
            # Nothing else is searched, because the user wants these ones
            raise SearchError(describe_error(name, exc)) from exc
        if lyrics:
            return lyrics, name
    for source in sources:
        name = ONLINE_LYRICS_SOURCES[source]
        best = NO_LYRICS
        try:
            for best in _ask_source(source, song, mode):
                pass
        except SEARCH_ERRORS as exc:
            errors.append(describe_error(name, exc))
        # An error does not discard what was found before it.
        if best[-1]:
            return best[-1], name
    if errors:
        raise SearchError("; ".join(errors))
    return None, None


def _get_chosen_lyrics(choice, mode):
    """Return the lyrics of a song chosen by the user, or ""."""
    song_id = int(choice["id"])
    if choice["source"] == "lrclib":
        records = _ask_lrclib(f"get/{song_id}")
    else:
        records = [_get_netease_lyrics(song_id)]
    # The user has seen the length, so it is taken for right
    return "".join(
        _rate({**record, "duration": 1}, 1, mode)[-1] for record in records
    )


def _ask_source(source, song, mode):
    """Yield the rank, the length gap and the lyrics of ever better records."""
    find_records = {
        "lrclib": _find_lrclib_records,
        "netease": _find_netease_records,
    }[source]
    best = NO_LYRICS
    for records in find_records(song):
        # In a tie, min() keeps the first one: the lyrics already found.
        candidates = [best]
        candidates += [_rate(record, song["length"], mode)
                       for record in records]
        previous, best = best, min(candidates, key=lambda item: item[:2])
        if best != previous:
            yield best
        if best[0] == 0:
            break


def _rate(record, seconds, mode):
    """Return the rank, the length gap and the lyrics of a record.

    The lower, the better. The rank is 0 for lyrics of the requested kind
    from a record with the length of the song, whose timestamps are right, 1
    for any other plain lyrics, and 2 if there is nothing.
    """
    synced = clean_lyrics(str(record.get("syncedLyrics") or ""))
    # Some are blank, or have timestamps but no words.
    if not re.search(r"\w", re.sub(r"\[.*?\]", "", synced)):
        synced = ""
    plain = clean_lyrics(str(record.get("plainLyrics") or ""))
    plain = plain or re.sub(
        r"^(\[[\d:.]+\][ \t]*)+", "", synced, flags=re.MULTILINE
    ).strip()
    gap = get_length_gap(record, seconds)
    wanted = synced if mode == ONLINE_LYRICS_SYNCED else plain
    if wanted and not gap:
        return 0, gap, wanted
    return (1, gap, plain) if plain else NO_LYRICS


def _find_lrclib_records(song):
    """Yield lists of LRCLIB records of a song, the most exact first.

    LRCLIB has a record for every album and length of a song. Some have only
    plain lyrics, or none at all. "get" returns the first record with that
    length, whatever it has; "search", up to 20 of any length.
    """
    title, seconds = song["title"], song["length"]
    names = list(dict.fromkeys([title, short_title(title)]))
    for name in names:
        yield _ask_lrclib(
            "get", track_name=name, artist_name=song["artists"],
            duration=round(seconds),
        )
    for name in names:
        records = _ask_lrclib(
            "search", track_name=name, artist_name=song["artists"]
        )
        yield [
            record for record in records
            if is_same_song(record, title, seconds)
        ]


def _ask_lrclib(action, **query):
    """Ask LRCLIB for records and return a list, which may be empty."""
    answer = download_json(f"{LRCLIB_URL}/{action}", **query)
    if answer is None:
        return []
    records = answer if isinstance(answer, list) else [answer]
    if not all(isinstance(record, dict) for record in records):
        raise ValueError("unexpected answer")
    return records


def _find_netease_records(song):
    """Yield lists with a record of NetEase, in the format of LRCLIB.

    NetEase first returns the songs and then the lyrics of each one.
    """
    title, artist, seconds = song["title"], song["artists"], song["length"]
    answer = _ask_netease(
        "search/get", s=f"{short_title(title)} {artist}", type=1, limit=20
    )
    songs = []
    for result in answer["result"].get("songs", []):
        name = " ".join(str(item["name"]) for item in result["artists"])
        record = {
            "id": result["id"],
            "trackName": result["name"],
            "duration": result["duration"] / 1000,
        }
        # With the same title and length, one name in common is enough:
        # artists are often written or listed in different ways.
        is_near = get_length_gap(record, seconds) == 0 and (
            not set(split_words(name)).isdisjoint(split_words(artist))
        )
        if is_same_song(record, title, seconds) and (
            is_near or is_same_artist(name, artist)
        ):
            songs.append(record)
    songs.sort(key=lambda record: get_length_gap(record, seconds))
    for record in songs[:NETEASE_MAX_SONGS]:
        yield [{**record, **_get_netease_lyrics(record["id"])}]


def _get_netease_lyrics(song_id):
    """Return the lyrics of a song of NetEase, in the format of LRCLIB."""
    answer = _ask_netease("song/lyric", id=song_id, lv=1, kv=1, tv=-1)
    text = str((answer.get("lrc") or {}).get("lyric") or "")
    if NO_LYRICS_NOTE.search(text):
        return {}
    text = drop_credits(text)
    synced = sort_lrc(text)
    return {"syncedLyrics": synced} if synced else {"plainLyrics": text}


def _ask_netease(action, **query):
    """Ask NetEase something and return its answer."""
    answer = download_json(f"{NETEASE_URL}/{action}", **query)
    if not answer or answer["code"] != 200:
        raise ValueError(f"unexpected answer: {str(answer)[:100]}")
    return answer


def search_songs(text, sources=tuple(ONLINE_LYRICS_SOURCES)):
    """Search for songs by any words, for the user to choose one.

    Return the songs, with the services in the given order, and the errors of
    the services that have failed. The fields of a song are:

        source       Key of ONLINE_LYRICS_SOURCES
        source_name  The same for the user
        id           Identifier in that service
        title, artist, album
        length       Seconds, 0 if it is not known
        synced       Whether the lyrics have timestamps, None if it is not
                     known
    """
    searches = {"lrclib": _search_lrclib, "netease": _search_netease}
    songs, errors = [], []
    with concurrent.futures.ThreadPoolExecutor() as executor:
        futures = {
            source: executor.submit(searches[source], text)
            for source in sources
        }
    for source, future in futures.items():
        name = ONLINE_LYRICS_SOURCES[source]
        try:
            # Many only differ in the album
            unique = {}
            for song in future.result():
                key = (
                    song["title"].casefold(), song["artist"].casefold(),
                    round(song["length"]), song["synced"],
                )
                unique.setdefault(
                    key, {"source": source, "source_name": name, **song})
            songs += list(unique.values())[:SEARCH_MAX_SONGS]
        except SEARCH_ERRORS as exc:
            errors.append(describe_error(name, exc))
    return songs, errors


def _search_lrclib(text):
    """Search for songs with lyrics in LRCLIB."""
    return [
        {
            "id": record["id"],
            "title": str(record.get("trackName") or ""),
            "artist": str(record.get("artistName") or ""),
            "album": str(record.get("albumName") or ""),
            "length": float(record.get("duration") or 0),
            "synced": bool(record.get("syncedLyrics")),
        }
        for record in _ask_lrclib("search", q=text)
        if record.get("syncedLyrics") or record.get("plainLyrics")
    ]


def _search_netease(text):
    """Search for songs in NetEase, which does not tell if they have lyrics."""
    answer = _ask_netease("search/get", s=text, type=1, limit=SEARCH_MAX_SONGS)
    return [
        {
            "id": result["id"],
            "title": str(result["name"]),
            "artist": ", ".join(str(item["name"])
                                for item in result["artists"]),
            "album": str((result.get("album") or {}).get("name") or ""),
            "length": result["duration"] / 1000,
            "synced": None,
        }
        for result in answer["result"].get("songs", [])
    ]


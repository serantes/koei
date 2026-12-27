"""Translation of lyrics with the web service of Google Translate."""

import json
import math
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from ..i18n import i18ncp
from .online import (
    DOWNLOAD_TIMEOUT,
    MAX_DOWNLOAD_SIZE,
    SEARCH_ERRORS,
    USER_AGENT,
    SearchError,
    describe_error,
)

SERVICE_NAME = "Google"
TRANSLATE_URL = "https://translate.googleapis.com/translate_a/single"
# The service rejects longer texts, in characters.
MAX_TEXT = 4000
TOO_MANY_REQUESTS = 429
# Seconds without asking after that answer. Asking again too soon makes the
# service refuse for longer, so each time the wait is twice the previous one.
FIRST_WAIT = 10 * 60
LONGEST_WAIT = 4 * 3600
# Codes of the service and names of the languages, in themselves.
LANGUAGES = {
    "id": "Bahasa Indonesia", "ms": "Bahasa Melayu", "ca": "Català",
    "cs": "Čeština", "da": "Dansk", "de": "Deutsch", "et": "Eesti",
    "en": "English", "es": "Español", "eu": "Euskara", "fr": "Français",
    "ga": "Gaeilge", "gl": "Galego", "hr": "Hrvatski", "it": "Italiano",
    "lv": "Latviešu", "lt": "Lietuvių", "hu": "Magyar", "nl": "Nederlands",
    "no": "Norsk", "pl": "Polski", "pt": "Português (Brasil)",
    "pt-PT": "Português (Portugal)", "ro": "Română", "sk": "Slovenčina",
    "sl": "Slovenščina", "fi": "Suomi", "sv": "Svenska", "vi": "Tiếng Việt",
    "tr": "Türkçe", "el": "Ελληνικά", "bg": "Български", "ru": "Русский",
    "sr": "Српски", "uk": "Українська", "iw": "עברית", "ar": "العربية",
    "fa": "فارسی", "hi": "हिन्दी", "th": "ไทย", "ko": "한국어",
    "ja": "日本語", "zh-CN": "简体中文", "zh-TW": "繁體中文",
}


class _Pause:
    """Time during which the service must not be asked."""

    def __init__(self):
        self.lock = threading.Lock()
        self.until = 0
        self.wait = 0

    def check(self):
        """Raise SearchError if it is too soon to ask."""
        left = self.until - time.monotonic()
        if left > 0:
            raise SearchError(i18ncp(
                "@info",
                "Google has received too many requests. Koei will not ask "
                "again for %1 minute.",
                "Google has received too many requests. Koei will not ask "
                "again for %1 minutes.",
                math.ceil(left / 60)))

    def start(self, retry_after):
        """Start a pause, as long as the service says if it does."""
        with self.lock:
            # Another thread may have started it.
            if self.until <= time.monotonic():
                self.wait = min(max(self.wait * 2, FIRST_WAIT), LONGEST_WAIT)
                seconds = (int(retry_after)
                           if (retry_after or "").isdecimal() else 0)
                self.until = time.monotonic() + max(self.wait, seconds)

    def reset(self):
        """Forget the previous pauses, since the service has answered."""
        self.wait = 0


_pause = _Pause()


def _ask(text, language):
    """Return the translation of a text, whatever its language is."""
    query = urllib.parse.urlencode(
        {"client": "gtx", "sl": "auto", "tl": language, "dt": "t"})
    request = urllib.request.Request(
        f"{TRANSLATE_URL}?{query}",
        # In the body, since the lyrics are too long for an address.
        data=urllib.parse.urlencode({"q": text}).encode(),
        headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(
        request, timeout=DOWNLOAD_TIMEOUT
    ) as response:
        answer = json.loads(response.read(MAX_DOWNLOAD_SIZE))
    return "".join(part[0] or "" for part in answer[0])


def _groups(lines):
    """Yield lists of lines that are short enough for a request."""
    group, size = [], 0
    for line in lines:
        if group and size + len(line) + 1 > MAX_TEXT:
            yield group
            group, size = [], 0
        group.append(line)
        size += len(line) + 1
    if group:
        yield group


def translate(texts, language):
    """Translate a list of texts, which are parts of the same lyrics.

    Args:
        texts: Texts, which may have several lines.
        language: One of the codes of LANGUAGES.

    Raises:
        SearchError: The service has failed, or it is too soon to ask it.
    """
    # The lines that the song repeats are only sent once.
    lines = list(dict.fromkeys(
        line.strip() for text in texts for line in text.split("\n")
        if line.strip()))
    translated = {"": ""}
    try:
        for group in _groups(lines):
            _pause.check()
            answer = _ask("\n".join(group), language).split("\n")
            _pause.reset()
            if len(answer) != len(group):
                raise ValueError("unexpected answer")
            translated.update(zip(group, map(str.strip, answer)))
    except SEARCH_ERRORS as exc:
        if (isinstance(exc, urllib.error.HTTPError)
                and exc.code == TOO_MANY_REQUESTS):
            _pause.start(exc.headers.get("Retry-After"))
            _pause.check()
        raise SearchError(describe_error(SERVICE_NAME, exc)) from exc
    # Those that already have a translation would show the same line twice.
    return ["\n".join(dict.fromkeys(
        translated[line.strip()] for line in text.split("\n")))
        for text in texts]

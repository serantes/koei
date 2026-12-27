"""Translation of the interface, with the conventions of KDE's KI18n.

There are no Python bindings for KI18n, so its functions are here on top of
gettext. The messages are in English, have a context with the semantic markers
of KDE and use the ``%1`` placeholders. The language comes from the
environment (``LANGUAGE``, ``LC_ALL``, ``LC_MESSAGES``, ``LANG``).
"""

import gettext
import re
from pathlib import Path

DOMAIN = "koei"
LOCALE_DIR = Path(__file__).resolve().parent / "locale"
SOURCE_LANGUAGE = "en"

_catalog = gettext.translation(DOMAIN, LOCALE_DIR, fallback=True)


def _fill(message, args):
    def value(match):
        number = int(match[1])
        return str(args[number - 1]) if 0 < number <= len(args) else match[0]

    return re.sub(r"%(\d+)", value, message)


def i18n(text, *args):
    """Translate a message and fill its placeholders."""
    return _fill(_catalog.gettext(text), args)


def i18nc(context, text, *args):
    """Translate a message that has a context."""
    return _fill(_catalog.pgettext(context, text), args)


def i18np(singular, plural, count, *args):
    """Translate a message that depends on a number, which is ``%1``."""
    return _fill(
        _catalog.ngettext(singular, plural, count), (count, *args))


def i18ncp(context, singular, plural, count, *args):
    """Translate a message that has a context and depends on a number."""
    return _fill(
        _catalog.npgettext(context, singular, plural, count), (count, *args))


def language():
    """Return the code of the language of the interface."""
    return _catalog.info().get("language") or SOURCE_LANGUAGE

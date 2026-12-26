"""Translation of the interface with gettext.

Messages are in English and use the ``%1`` placeholders of KDE. The language
comes from the environment (``LANGUAGE``, ``LC_ALL``, ``LC_MESSAGES``,
``LANG``).
"""

import gettext
import re
from pathlib import Path

DOMAIN = "koei"
LOCALE_DIR = Path(__file__).resolve().parent / "locale"

_catalog = gettext.translation(DOMAIN, LOCALE_DIR, fallback=True)


def i18n(text, *args):
    """Translate a message and fill its placeholders."""
    message = _catalog.gettext(text)
    if not args:
        return message
    return re.sub(
        r"%(\d)", lambda match: str(args[int(match[1]) - 1]), message)

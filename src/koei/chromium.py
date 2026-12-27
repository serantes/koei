"""Chromium flags and the Widevine library that QtWebEngine loads."""

import glob
import os

WIDEVINE_LIBRARY = "libwidevinecdm.so"
WIDEVINE_PATTERNS = (
    f"/opt/google/chrome*/WidevineCdm/**/{WIDEVINE_LIBRARY}",
    f"/usr/lib*/chromium*/WidevineCdm/**/{WIDEVINE_LIBRARY}",
    f"/usr/lib*/chromium*/{WIDEVINE_LIBRARY}",
    f"~/.mozilla/firefox/*/gmp-widevinecdm/*/{WIDEVINE_LIBRARY}",
    f"~/.config/mozilla/firefox/*/gmp-widevinecdm/*/{WIDEVINE_LIBRARY}",
)


def find_widevine():
    """Return the path of an installed Widevine library, or ''."""
    for pattern in WIDEVINE_PATTERNS:
        matches = glob.glob(os.path.expanduser(pattern), recursive=True)
        if matches:
            return max(matches)
    return ""


def configure_chromium(widevine_path):
    """Set the Chromium flags. Must run before QApplication is created."""
    flags = [
        os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", ""),
        # This program has its own MPRIS service.
        # The page that plays the music is always hidden.
        "--disable-background-timer-throttling",
        "--disable-renderer-backgrounding",
        "--disable-features=HardwareMediaKeyHandling,MediaSessionService",
    ]
    if widevine_path:
        flags.append(f'--widevine-path="{widevine_path}"')
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = " ".join(flags).strip()

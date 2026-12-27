#!/usr/bin/env bash
# Extract the messages, as KDE's scripty does. It defines $XGETTEXT and $podir;
# to run it by hand, use tools/update-translations.sh.
cd "$(dirname "$0")" || exit 1
find src -name '*.py' | sort | $XGETTEXT --files-from=- --language=Python \
    -o "$podir/koei.pot"

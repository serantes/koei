#!/usr/bin/env bash
# Update po/koei.pot, merge it into every po/<lang>/koei.po and compile the
# catalogs, so that Koei finds them when it runs from the source tree.
#
# Start a new language with:
#   mkdir po/<lang> && msginit -i po/koei.pot -l <lang> -o po/<lang>/koei.po
set -euo pipefail
cd "$(dirname "$0")/.."

find src -name '*.py' | sort | xgettext --files-from=- --language=Python \
    --from-code=UTF-8 --keyword=i18n:1 --package-name=koei \
    --msgid-bugs-address=https://github.com/serantes/koei/issues \
    --output=po/koei.pot

for po in po/*/koei.po; do
    [ -e "$po" ] || continue
    lang=$(basename "$(dirname "$po")")
    msgmerge --quiet --update --backup=none "$po" po/koei.pot
    mkdir -p "src/koei/locale/$lang/LC_MESSAGES"
    msgfmt --check --statistics \
        -o "src/koei/locale/$lang/LC_MESSAGES/koei.mo" "$po"
done

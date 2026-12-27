#!/usr/bin/env bash
# Update po/koei.pot, merge it into every po/<lang>/koei.po and compile the
# catalogs, so that Koei finds them when it runs from the source tree.
#
# Start a new language with:
#   mkdir po/<lang> && msginit -i po/koei.pot -l <lang> -o po/<lang>/koei.po
set -euo pipefail
cd "$(dirname "$0")/.."

# The keywords of KI18n.
export XGETTEXT="xgettext --from-code=UTF-8 --add-comments=i18n: \
    --package-name=koei \
    --msgid-bugs-address=https://github.com/serantes/koei/issues \
    -k -ki18n:1 -ki18nc:1c,2 -ki18np:1,2 -ki18ncp:1c,2,3"
export podir=po
bash Messages.sh

for po in po/*/koei.po; do
    [ -e "$po" ] || continue
    lang=$(basename "$(dirname "$po")")
    msgmerge --quiet --update --backup=none "$po" po/koei.pot
    mkdir -p "src/koei/locale/$lang/LC_MESSAGES"
    msgfmt --check --statistics \
        -o "src/koei/locale/$lang/LC_MESSAGES/koei.mo" "$po"
done

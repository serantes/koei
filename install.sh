#!/usr/bin/env bash
# Install Koei for the current user, or remove it with --uninstall.
#
# The program goes to its own virtual environment, which uses the PySide6 and
# dbus-python packages of the distribution.
set -euo pipefail
cd "$(dirname "$0")"

data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
venv="$HOME/.local/opt/koei"
command="$HOME/.local/bin/koei"
desktop="$data_home/applications/koei.desktop"
icons="$data_home/icons/hicolor"

case "${1:-}" in
    "") ;;
    --uninstall)
        rm -rf "$venv"
        rm -f "$command" "$desktop" "$icons"/*/apps/koei.png \
            "$icons/scalable/apps/koei.svg"
        echo "Koei was removed. Your session and settings are kept."
        exit 0
        ;;
    *)
        echo "Usage: $0 [--uninstall]" >&2
        exit 2
        ;;
esac

if ! python3 -c "import PySide6.QtWebEngineWidgets" 2>/dev/null; then
    echo "PySide6 with QtWebEngine was not found." >&2
    echo "Install it with the package manager of your distribution." >&2
    exit 1
fi
if ! command -v msgfmt >/dev/null; then
    echo "msgfmt was not found. Install GNU gettext." >&2
    exit 1
fi
if ! python3 -c "import dbus" 2>/dev/null; then
    echo "Note: without dbus-python there will be no desktop controls." >&2
fi

python3 -m venv --clear --system-site-packages "$venv"
"$venv/bin/python" -m pip install --quiet --disable-pip-version-check .

mkdir -p "$(dirname "$command")"
ln -sfn "$venv/bin/koei" "$command"
for icon in data/icons/hicolor/*/apps/koei.png \
        data/icons/hicolor/scalable/apps/koei.svg; do
    install -Dm644 "$icon" "$icons/${icon#data/icons/hicolor/}"
done
install -Dm644 data/koei.desktop "$desktop"
sed -i "s|^Exec=koei|Exec=\"$command\"|" "$desktop"

echo "Koei was installed. Start it from the menu or with $command"

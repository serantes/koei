#!/usr/bin/env bash
# Create the icons from data/artwork/logo.png. Needs ImageMagick.
set -euo pipefail
cd "$(dirname "$0")/.."

for size in 16 22 24 32 48 64 128 256 512; do
    target="data/icons/hicolor/${size}x${size}/apps/koei.png"
    mkdir -p "$(dirname "$target")"
    magick data/artwork/logo.png -resize "${size}x${size}" -strip "$target"
done
# Used when Koei runs without being installed.
cp data/icons/hicolor/256x256/apps/koei.png src/koei/images/koei.png

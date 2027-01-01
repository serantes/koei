# Koei

<img src="./data/icons/hicolor/256x256/apps/koei.png" alt="Koei logo" width="160">

A desktop player for Apple Music subscribers on Linux, made with PySide6.

Koei has its own window for your library, searches and queue. The playback is
done by the official Apple Music web player, which runs in a hidden page: you
sign in on Apple's website, and Koei never sees or stores your password.

> Koei is an independent project. It is not affiliated with, authorized or
> endorsed by Apple Inc. Apple Music is a trademark of Apple Inc. You need your
> own Apple Music subscription.

## Features

- Search in the Apple Music catalog and in your library, by song, album,
  artist, album artist or playlist, or for everything at once.
- Artists, albums, songs, playlists and recently added music of your library.
- Charts, and the popular songs and similar artists of each artist.
- Favorites, and adding music to your library and your playlists.
- Queue that you can edit: add songs, albums, playlists or whole artists, move
  or remove songs and albums, and undo the changes.
- Saved queues, organized in folders.
- Shuffle, repeat, seek, volume and sleep timer.
- Panel with the current song, its details and its lyrics, which follow the
  song and can be edited, searched for, translated and romanized.
- History of the songs played and of the searches.
- Media keys, desktop widgets and `playerctl`, through
  [MPRIS](https://specifications.freedesktop.org/mpris-spec/latest/).
- Icon in the system tray, to keep the music without the window.
- Interface and manual in English, Spanish and Galician.

## Requirements

- Linux and Python 3.12 or later.
- PySide6 6.8 or later, with a QtWebEngine that can play AAC. Use the packages
  of your distribution: **the PySide6 wheels from PyPI cannot play AAC**.
- The Widevine library, `libwidevinecdm.so`. It is not free software and Koei
  does not include it. Koei looks for the one installed by Google Chrome,
  Chromium or Firefox; Firefox downloads it when you play protected content.
- Optional: dbus-python, for the desktop controls.
- Optional: the LMDB library, `liblmdb`, to save lyrics and to romanize
  Japanese. Most distributions have it installed.
- To install: `msgfmt`, from GNU gettext, and the `venv` module of Python.

Koei is developed on openSUSE Tumbleweed. Other distributions should work, but
have not been tested.

## Installation

```sh
git clone https://github.com/serantes/koei.git
cd koei
./install.sh
```

This installs Koei for your user, with its entry in the applications menu. The
program is in `~/.local/opt/koei` and the command in `~/.local/bin/koei`.

To update, run `git pull` and `./install.sh` again. To remove it, run
`./install.sh --uninstall`.

## Usage

Start Koei from the menu or with `koei`. The first time, press **Sign in** and
sign in on the page that opens; it closes by itself afterwards. Double-click a
song to play it.

The manual explains everything else: searches, queue, lyrics, settings, keyboard
shortcuts, troubleshooting and where your data is. It is also in the **Help**
menu, in the language of your desktop.

- [Manual in English](src/koei/manual/en.md)
- [Manual en español](src/koei/manual/es.md)
- [Manual en galego](src/koei/manual/gl.md)

## Development

To run Koei and its tests from the source tree, with the PySide6 of the
distribution, pytest and pytest-qt:

```sh
tools/update-translations.sh
PYTHONPATH=src python3 -m koei --debug
python3 -m pytest
ruff check
```

The tests need no display, network or Apple account. `src/koei/js/bridge.js`
controls MusicKit inside the page and `src/koei/backend.py` is its other end.

### Images

The logo is `data/artwork/logo.png`. After changing it, run
`tools/update-icons.sh` to create the PNG icons again, and update
`data/icons/hicolor/scalable/apps/koei.svg`, its vector version, by hand. The
splash screen is `src/koei/images/splash.jpeg`.

### Translations

Koei follows the conventions of KDE's KI18n. The messages are in English in the
code, with `i18nc()` and `i18ncp()` and a context that has the
[semantic markers](https://develop.kde.org/docs/plasma/i18n/) of KDE.
`Messages.sh` extracts them, and the translations are in `po/<language>/koei.po`.
After changing a message, run `tools/update-translations.sh`, which also explains
how to start a language.

The manual is in `src/koei/manual`, with a file for each language. The names of
the interface go in bold, and the tests check that they match the translations.

## License

The search, the romanization and the storage of the lyrics come from
plasmusic-toolbar-lyrics, by the same author. The Japanese dictionary is a
compact version of IPADIC, with [its own license](src/koei/lyrics/dictionary/COPYING).

Koei is free software under the [GNU General Public License](LICENSE), version
3 or later.

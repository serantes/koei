# Koei

<img src="data/icons/hicolor/256x256/apps/koei.png" alt="Koei logo" width="160">

A desktop player for Apple Music subscribers on Linux, made with PySide6.

Koei has its own window for your library, searches and queue. The playback is
done by the official Apple Music web player, which runs in a hidden page: you
sign in on Apple's website, and Koei never sees or stores your password.

> Koei is an independent project. It is not affiliated with, authorized or
> endorsed by Apple Inc. Apple Music is a trademark of Apple Inc. You need your
> own Apple Music subscription.

## Features

- Search in the Apple Music catalog and in your library, by song, album,
  artist, album artist or playlist.
- Artists, albums, songs, playlists and recently added music of your library.
- Queue that you can edit: add songs, albums, playlists or whole artists, and
  move or remove songs and albums.
- Shuffle, repeat, seek and volume.
- History of the songs played and of the searches.
- Media keys, desktop widgets and `playerctl`, through
  [MPRIS](https://specifications.freedesktop.org/mpris-spec/latest/).
- Interface in English and Spanish.

## Requirements

- Linux and Python 3.12 or later.
- PySide6 6.8 or later, with a QtWebEngine that can play AAC. Use the packages
  of your distribution: **the PySide6 wheels from PyPI cannot play AAC**.
- The Widevine library, `libwidevinecdm.so`. It is not free software and Koei
  does not include it. Koei looks for the one installed by Google Chrome,
  Chromium or Firefox; Firefox downloads it when you play protected content.
- Optional: dbus-python, for the desktop controls.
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
sign in on the page that opens; it closes by itself afterwards. Passkeys are
not supported, so Apple asks for your password. To sign out, press **Apple
website** and do it there.

A search looks for the kind of items of the section that is selected in the
sidebar: artists in **Artists**, albums in **Albums**, and so on. The list next
to the search field changes it.

Searches for songs and albums look only at the title, and those for album
artists, only at the artist of the album. All the words must be there, but case
and accents do not matter.

Double-click an artist to see its albums and singles, the newest first; an
album or playlist, to see its songs; and a song, to add it to the end of the
queue. If the queue was empty, it starts to play.

Right-click anything to add it to the queue, at the end or right after the
current song. An artist adds all its albums and singles, from the oldest to the
newest.

In **Queue**, double-click a song to play it. Drag songs to move them, or use
the right-click menu or the **Queue** menu, which also move or remove whole
albums. Select several songs with Ctrl or Shift.

The arrow of the search field shows the previous searches, and **History** in
the sidebar, the songs played. Each has a button that clears it. Both keep 25
items; to change it, or to record nothing, use **Settings > Configure Koei**.

| Keys | Action |
|---|---|
| Ctrl+Space | Play or pause |
| Ctrl+Left, Ctrl+Right | Previous or next song |
| Ctrl+F | Search |
| Alt+Up, Alt+Down | Move the selected songs of the queue |
| Alt+Shift+Up, Alt+Shift+Down | Move the album in the queue |
| Ctrl+Shift+A | Select the album in the queue |
| Del, Shift+Del | Remove the selected songs, or the album, from the queue |
| Alt+Left | Go back |
| Ctrl+Q | Quit |

| Option | Description |
|---|---|
| `--widevine-path PATH` | Path of `libwidevinecdm.so`, if it is not found |
| `--url URL` | Address of the web player |
| `--user-agent TEXT` | Browser identification sent to the site |
| `--debug` | Print the messages and requests of the web player |

## Troubleshooting

- **"Playback needs: the Widevine DRM module"**: install Google Chrome, or play
  something protected in Firefox, or give the path with `--widevine-path`.
- **"Playback needs: the AAC codec in QtWebEngine"**: your QtWebEngine was built
  without proprietary codecs. Look for another build in your distribution, and
  check that you are not using the PySide6 of PyPI.
- **Only 30 seconds of each song are played**: you are not signed in, or the
  account has no subscription.
- **Something else**: run `koei --debug`. Before you share the output, check
  that it has no personal data.

## Data

- `~/.local/share/koei`: the web session. Treat it as private, since it keeps
  you signed in.
- `~/.config/koei`: volume, window size, and history of songs and searches.
- `~/.cache/koei`: artwork.

Delete these directories to start again from scratch.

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

The messages are in English in the code, and the translations in
`po/<language>/koei.po`. After changing a message, run
`tools/update-translations.sh`, which also explains how to start a language.

## License

Koei is free software under the [GNU General Public License](LICENSE), version
3 or later.

# Koei Manual

Koei is a desktop player for Apple Music subscribers on Linux. The playback is
done by the official Apple Music web player, which runs in a hidden page: you
sign in on Apple's website, and Koei never sees or stores your password.

Koei is an independent project. It is not affiliated with, authorized or
endorsed by Apple Inc. You need your own Apple Music subscription.

## First steps

1. Start Koei from the applications menu or with the command `koei`.
2. Press **Sign in** and sign in on the page that opens. It closes by itself
   afterwards. Passkeys are not supported, so Apple asks for your password.
3. Choose a section in the sidebar, or search for something.
4. Double-click a song. It is added to the queue and, if the queue was empty,
   it starts to play.

Without signing in you can search, but only previews of the songs are played.

To sign out, press **Apple website** and do it there.

## The window

- At the top are the search field and its options.
- On the left is the sidebar, with **Artists**, **Albums**, **Songs** and
  **Playlists** of your library, **History**, **Recently added**, **Queue** and
  **Saved queues**.
- In the center is the list of the section or of the search. Double-click an
  artist to see its albums and singles, the newest first, and an album or
  playlist to see its songs. The button with an arrow goes back.
- On the right is the song panel.

The song that is playing has the mark ▶ and a colour of its own in the lists,
different from that of the selection.

## Searching

A search looks for the kind of items of the section that is selected in the
sidebar. The list next to the search field changes it, and the other one chooses
between the Apple Music catalog and **My library**.

| Type | What it finds |
|---|---|
| **Songs** | Those with all the words in the title or in the artist, as in `radiohead creep` |
| **Albums** | Those with all the words in the title. You can add the artist, but the artist alone does not find all their albums. |
| **Album artist** | The albums of an artist |
| **Artists**, **Playlists** | What Apple Music finds |

Case and accents do not matter. The arrow of the search field shows the previous
searches, and the button next to it clears them.

## Filtering

Write in **Filter…**, below any list, to see only what has that text in the title,
the artist or the album. Accents do not matter. Esc clears the filter, and so does
going to another list; **Back** recovers it.

The button with the letter A is **Match case**, and the list next to it chooses
how the text is understood:

- **Plain Text**: as it is written.
- **Glob Pattern**: `*` is any text, `?` any character and `[abc]` one of those.
  With them, the pattern is for the whole title, artist or album: `love*` finds
  those that start with “love”. Without them, it is the same as the plain text.
- **Regular Expression**: with the syntax of Python.

Long lists are loaded in parts, so finding everything in a large library may take a
while. In the results of a search, the filter looks at the first 500; scroll down to
load more.

In **Queue**, the songs that are hidden are still played. The actions for songs only
affect those that are seen, but those for albums and **Clear queue** also affect the
hidden ones. In **Saved queues**, the filter is for the names of the queues and the
folders, and a folder that matches shows everything that it has.

## Queue

### Adding music

Double-click a song to add it to the end of the queue. To add an album, a
playlist or an artist, or to choose the place, right-click it or use the
**Queue** menu:

- **Replace queue** plays it instead of the queue, whose songs are removed.
- **Add to queue** puts it at the end.
- **Play next** puts it right after the current song.

An artist adds all its albums and singles, and all the options let you
choose whether the oldest or the newest go first.

### Changing the queue

Open **Queue** in the sidebar. Double-click a song to play it.

- Drag songs to move them, or use the right-click menu or the **Queue** menu.
- Select several songs with Ctrl or Shift.
- The actions for albums move or remove all the songs of the album that are
  together.
- **Clear queue** removes everything.

Each song shows its artist, its album with the year, its track and, if the album
has several, its disc. Above the list are the number of songs and their total
duration.

When another song starts, the list moves to show it if it is out of sight.

### Saving queues

**Save queue…**, above the list of the queue and in the **Queue** menu, keeps the
songs of the queue with a name, in a folder if you want. With the name of another
queue of that folder, it asks whether to replace it.

They are in **Saved queues**, in the sidebar. Double-click one to see its songs.
These actions are in the buttons and in the right-click menu:

- **Replace queue** plays the saved queue instead of the current one, whose songs
  are removed.
- **Add to queue** puts its songs at the end.
- **New folder…** creates a folder, inside the selected one if there is any.
- **Rename…** and **Delete** are for queues and folders. Deleting a folder also
  deletes what it has.
- **Move to folder** changes the folder. You can also drag queues and folders.

### The next time

When Koei is closed it saves the queue, and the next time it opens **Queue** and
goes on from the same point. If the music was paused, it waits for you to press play. This can be
changed in the settings.

## Song panel

The panel has two tabs:

- **Details**: the cover, the progress, the volume, the controls and the details
  of the song. Select a text and open its menu with the right button: **Search**
  looks for it in the browser, with the search engine that you choose.
- **Lyrics**: the lyrics of the song.

Hide it or show it with F9 or with the button next to the tabs. When its controls
are not visible, there is a bar with them at the bottom.

## Lyrics

Koei asks Apple Music for the lyrics, which needs you to be signed in. If it does
not have them, it searches in [LRCLIB](https://lrclib.net) and
[NetEase](https://music.163.com), which receive the title and the artist of the song.
This is done while the panel is visible. To avoid it, turn off **Search for lyrics
on the Internet** in the settings, which also stops asking Apple Music.

The lyrics that are found are kept in a cache, so they are not searched for again
and do not need the Internet. Next to their source it says when they come from it.
Those of LRCLIB and NetEase are replaced if Apple Music has the lyrics, unless they
follow the song and the ones of Apple Music do not.

Lyrics with times follow the song. Click on a line to go to that moment. If you
scroll them, they stop following the song for 5 seconds.

- **Language** shows the lyrics in your language, and pressing it again goes back
  to the original ones. The translation is made by Google, which receives the
  lyrics; nothing is sent until you turn it on, and then each song is translated
  until you turn it off. The language is that of Koei, unless you choose another
  one in the settings. Each translation is saved, so it is only requested once.
- **Romanize**, in the list of that button, shows Japanese and Korean in Latin letters. Many Japanese
  characters have several readings, so there may be mistakes.
- **Search…** finds a song that has another name in those services. The one that
  you choose is kept for that song, until you press **Forget choice**.
  Its lyrics are downloaded and replace the ones that the song had, after asking you.
- **Restore previous lyrics**, in the list of that button, goes back to the ones
  that were replaced. Choosing it again returns to the new ones.
- **Edit**, in the list of that button, changes the lyrics and saves them for that
  title, artist and album. Lines can start with their time, such as `[01:23.45]`.
  Delete all the text to go back to the lyrics of the services. Without the search
  for lyrics on the Internet, the button is this one.

## History

**History**, in the sidebar, has the last songs that you have played. The
**History** menu clears the songs and the searches.

## System tray

Minimize the window to hide it in the system tray; the music goes on. Click the
icon to show or hide the window, or right-click it for the controls.

Closing the window quits Koei, unless you choose in the settings that it stays in
the tray. Then, quit from the menu of the icon or with Ctrl+Q.

On Wayland, minimizing to the tray needs KDE Plasma and dbus-python. Without a
system tray, the window is minimized and closed as usual.

## Settings

Open them with **Settings > Configure Koei…**

| Option | What it does |
|---|---|
| **Played songs to remember:** | Size of the history. With **None**, nothing is recorded. |
| **Searches to remember:** | The same for the searches |
| **Search for lyrics on the Internet** | Uses the lyrics services |
| **Translate lyrics to:** | Language of the translations |
| **Save the queue when closing** | If it is off, Koei starts with an empty queue |
| **Continue where you left off** | If it is off, the queue comes back but the music does not start by itself |
| **Stay in the system tray when the window is closed** | Closing the window hides it instead of quitting |

## Language

Koei is in English, Spanish and Galician, and uses the language of your desktop.
To use another one, start it with the variable `LANGUAGE`, for example
`LANGUAGE=en koei`.

## Keyboard shortcuts

| Keys | Action |
|---|---|
| Ctrl+Space | Play or pause |
| Ctrl+Left, Ctrl+Right | Previous or next song |
| Ctrl+F | Search |
| Alt+Left | Go back |
| F9 | Show or hide the song panel |
| Alt+Up, Alt+Down | Move the selected songs of the queue |
| Alt+Shift+Up, Alt+Shift+Down | Move the album in the queue |
| Ctrl+S | Save the queue |
| F2, Del | Rename or delete the selected saved queue or folder |
| Ctrl+Shift+A | Select the album in the queue |
| Del, Shift+Del | Remove the selected songs, or the album, from the queue |
| F1 | Open this manual |
| Ctrl+Q | Quit |

The media keys, the desktop widgets and `playerctl` also control Koei, through
MPRIS. It needs dbus-python. MPRIS also gives them the lyrics of the song, with their
times if they have them; new ones are only searched for while the panel is visible.

## Command line options

| Option | Description |
|---|---|
| `--widevine-path PATH` | Path of `libwidevinecdm.so`, if it is not found |
| `--url URL` | Address of the web player |
| `--user-agent TEXT` | Browser identification sent to the site |
| `--debug` | Print the messages and requests of the web player |

## Troubleshooting

- *It says that the Widevine DRM module is needed*: install Google Chrome, or
  play something protected in Firefox, or give the path with `--widevine-path`.
- *It says that the AAC codec is needed*: your QtWebEngine was built without
  proprietary codecs. Look for another build in your distribution, and check
  that you are not using the PySide6 of PyPI.
- *Only 30 seconds of each song are played*: you are not signed in, or the
  account has no subscription.
- *It says that Google has received too many requests*: its service has a limit,
  which also counts those of other programs and devices of your network. Koei waits
  before asking again, and the lyrics that were already translated still work.
- *Something else*: run `koei --debug`. Before you share the output, check that
  it has no personal data.

## Your data

- `~/.local/share/iserantes/koei`: the web session, in `web`, the queue, in `queue.json`,
  the saved queues, in `saved_queues.json`, and the lyrics and songs that you have saved. Treat it as private, since it
  keeps you signed in.
- `~/.config/iserantes/koei`: the settings and the history of songs and searches.
- `~/.cache/iserantes/koei`: the artwork.

Delete these directories to start again from scratch.

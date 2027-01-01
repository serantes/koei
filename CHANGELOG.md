# Changelog

## 0.3.0 - Unreleased

- Search for everything at once, with the best results of each type, and get
  suggestions while you write.
- Charts, and the popular songs and similar artists of each artist.
- Go to the album or to the artist of a song, from the lists, the queue and the
  song that is playing.
- Favorites, and adding songs, albums and playlists to the library or to your
  playlists.
- Play now, without losing the queue.
- The changes of the queue can be undone and redone.
- Several songs, albums, artists or playlists can be selected in any list.
- The sections of the library can be sorted, and the explicit songs and albums
  have a mark.
- The lists can be loaded again, and those that fail have a button to retry.
- Shortcuts for the volume, to mute and to move in the song, and a button to
  mute.
- Sleep timer, for some minutes or until the end of the song.
- The manual can be searched, and its sections are shown as a tree.
- The searches ignore signs and the words that join names, so that `acdc` and
  `guns and roses` find their artists, and look at the composers of the songs.
  If nothing has all the words, they show what Apple Music finds.
- The search by album artist finds all the albums of the artist.
- The artists with more than 300 albums, such as many composers, open without
  waiting for all of them, with the most popular ones first. Only the songs of
  those 300 are added to the queue.
- Adding an artist to the queue takes a few requests, instead of one for each
  album.
- The first click on the results of a search does not repeat it.
- A search in the library without a session asks to sign in.
- The artists of the library have pictures, the covers of the uploaded songs do
  not expire, and the ones that could not be downloaded are tried again.
- If Apple Music does not answer, the songs of the previous queue are asked for
  again, and the ones that do not arrive are kept for the next time.
- Koei connects by itself when the network is back, and starts the web player
  again if it stops.
- A song that is paused while it waits for the network does not go on by
  itself.
- A list whose next part could not be loaded asks for it again.
- The errors of Apple Music, such as the limit of requests, are shown. They
  looked like empty lists and songs that do not exist.
- The songs are added to the queue in the order in which they are asked for,
  and those that are several times in a list are added all the times.
- The actions for albums tell apart two that are together and have the same
  name.
- Ctrl+S saves the lyrics while they are edited.
- A long title does not make the window wider.
- Back returns to the same place of the previous list, without loading it
  again.
- The progress bar can be moved with the wheel and the keys, and the time tells
  where it goes while it is dragged.
- The sections of the sidebar can be opened with the keys.
- Koei asks before clearing a history or discarding the changes of the lyrics.
- If the session has expired, the queue asks to sign in. It seemed to be
  loading without end.
- The web player takes up to 500 MB of disk, which can be changed in the
  settings. It took more than 1 GB.
- The web player takes half of the memory, because the pictures of its page are
  not loaded until its window is opened. The covers of the lists take much
  less, and have a limit.
- Selecting many songs of the queue does not freeze the window.

## 0.2.0 - Unreleased

- Search on the Internet for the text selected in the details of the song, with
  DuckDuckGo and other search engines.
- The lyrics of the song are given through MPRIS, with their times if they have
  them.

## 0.1.0 - Unreleased

First version.

- Search in the Apple Music catalog and in your library, by song, album,
  artist, album artist or playlist.
- Browse artists, albums, songs, playlists and recently added music.
- Queue that can be edited, with songs, albums, playlists or whole artists.
  It shows the year of each album.
- Filter for all the lists, by plain text, glob pattern or regular expression.
- The queue and the position are kept when the program is closed.
- Queues can be saved, in a tree of folders, to play them again.
- Shuffle, repeat, seek and volume.
- Panel with the cover, the controls, the details and the lyrics of the song.
- Lyrics of Apple Music, or of LRCLIB and NetEase, that are cached, follow the song and can be edited, translated to the
  language that you choose, or romanized if they are in Japanese or Korean.
- History of the songs played and of the searches, with a configurable size.
- Desktop controls through MPRIS.
- Icon in the system tray, where the window can be hidden.
- Splash screen while the player loads.
- Interface and manual in English, Spanish and Galician.

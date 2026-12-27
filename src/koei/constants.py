"""Names of the program and values that MusicKit uses."""

APP_NAME = "koei"
APP_TITLE = "Koei"

# Playback states.
STATES_PLAYING = (1, 2, 6, 8, 9)
STATE_PLAYING = 2
STATE_PAUSED = 3

# Repeat modes.
REPEAT_NONE, REPEAT_ONE, REPEAT_ALL = range(3)

SONG_TYPES = ("songs", "library-songs")
ALBUM_TYPES = ("albums", "library-albums")
ARTIST_TYPES = ("artists", "library-artists")
PLAYING_SONG_TYPE = "song"  # The type of the current song is another one.

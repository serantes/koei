"""Names of the program and values that MusicKit uses."""

APP_NAME = "koei"
APP_TITLE = "Koei"
# Folder that the configuration and the data share with other programs.
ORGANIZATION = "iserantes"
# The slash puts the settings in a folder of their own inside ORGANIZATION.
SETTINGS_NAME = f"{APP_NAME}/{APP_NAME}"
# MB of disk for what the web player downloads, which is mostly songs of some 8
# MB each. Without a limit, it takes more than 1 GB.
CACHE_SETTING = "web/cacheSize"
DEFAULT_CACHE_SIZE = 500
MIN_CACHE_SIZE, MAX_CACHE_SIZE = 50, 2000

# Percentage of the first time.
DEFAULT_VOLUME = 80

# Playback states.
STATES_PLAYING = (1, 2, 6, 8, 9)
STATE_NONE = 0
STATE_PLAYING = 2
STATE_PAUSED = 3

# Repeat modes.
REPEAT_NONE, REPEAT_ONE, REPEAT_ALL = range(3)

SONG_TYPES = ("songs", "library-songs")
ALBUM_TYPES = ("albums", "library-albums")
ARTIST_TYPES = ("artists", "library-artists")
PLAYING_SONG_TYPE = "song"  # The type of the current song is another one.
# Type of the rows that separate the items of a list in groups.
HEADER_TYPE = "header"
# The most searches that Apple suggests.
MAX_SUGGESTIONS = 10
# Start of the identifiers of the songs of the library.
LIBRARY_PREFIX = "i."

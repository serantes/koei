"""Lists that the window can show, and how to go back to them."""

from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial

from .constants import ALBUM_TYPES, ARTIST_TYPES, LIBRARY_PREFIX
from .fetch import (
    MAX_ALBUMS,
    PAGE_LIMIT,
    content_order,
    content_path,
    newest_first,
)
from .i18n import i18nc

ARTIST_PATH = "/v1/catalog/{storefront}/artists"
CHARTS_PATH = "/v1/catalog/{storefront}/charts"
# The most that Apple gives in one request of the charts.
CHARTS_LIMIT = 200


@dataclass(eq=False)
class Page:
    """List that is asked to Apple Music, or whose items are known.

    Attributes:
        path: Path of the request, or "" if the items are known.
        params: Parameters of the request.
        label: Text of its tab, if there are others.
        options: Those of ItemModel.load().
        items: Known items.
        contents: What the model had when another list was opened, or None.
        row: Item that was selected then.
        position: Value of the scroll bar.
    """

    path: str = ""
    params: dict = field(default_factory=dict)
    label: str = ""
    options: dict = field(default_factory=dict)
    items: list = field(default_factory=list)
    contents: dict | None = None
    row: int = -1
    position: int = 0


@dataclass(eq=False)
class Place:
    """What the window shows: a section, or what has been opened from it.

    Attributes:
        section: Name of the section.
        title: Heading.
        pages: The list, or one for each tab. The sections that follow
            something, such as the queue, have none.
        tab: Number of the page that is open.
        filter_text: Text with which it was filtered.
        selected: Identifiers of the songs that were selected, if it has no
            pages.
        position: Value of the scroll bar, if it has no pages.
        reopen: Function that opens it again if it could not be shown, for
            example without an account, or None.
    """

    section: str
    title: str = ""
    pages: list = field(default_factory=list)
    tab: int = 0
    filter_text: str = ""
    selected: list = field(default_factory=list)
    position: int = 0
    reopen: Callable | None = None


def item_pages(item):
    """Return the lists that an album, a playlist or an artist opens."""
    page = {"limit": PAGE_LIMIT}
    contents = Page(
        content_path(item), page, options={"arrange": content_order(item)})
    if item["type"] not in ARTIST_TYPES:
        return [contents]
    path = f"{ARTIST_PATH}/{catalog_id(item)}"
    pages = [_albums_page(contents.path)]
    if is_in_library(item):
        contents.label = i18nc("@title:tab", "In my library")
        if not catalog_id(item):
            return [contents]
        pages = [contents, _albums_page(f"{path}/albums")]
    return [
        *pages,
        Page(f"{path}/view/top-songs", page,
             i18nc("@title:tab", "Popular songs")),
        Page(f"{path}/view/similar-artists", {},
             i18nc("@title:tab", "Similar artists"))]


def _albums_page(path):
    """Return the albums that an artist has in the catalog."""
    return Page(
        path, {"limit": PAGE_LIMIT}, i18nc("@title:tab", "Albums"),
        {"arrange": newest_first, "limit": MAX_ALBUMS,
         "long_notice": i18nc(
             "@info", "There are more than %1 albums, so the most popular "
             "ones go first.", MAX_ALBUMS)})


def chart_pages():
    """Return the most played things in the country of the user."""
    pages = [
        Page(CHARTS_PATH, {"types": kind, "limit": PAGE_LIMIT}, label)
        for kind, label in (
            ("songs", i18nc("@title:tab", "Songs")),
            ("albums", i18nc("@title:tab", "Albums")),
            ("playlists", i18nc("@title:tab", "Playlists")))]
    # Apple does not give them alone.
    return pages + [
        Page(CHARTS_PATH,
             {"types": "playlists", "with": group, "limit": CHARTS_LIMIT},
             label, {"arrange": partial(_of_group, group)})
        for group, label in (
            ("dailyGlobalTopCharts", i18nc("@title:tab", "By country")),
            ("cityCharts", i18nc("@title:tab", "By city")))]


def _of_group(group, items):
    return [item for item in items if item["group"] == group]


def is_in_library(item):
    """Return whether an identifier is that of the library of the user."""
    # The song that is playing has the same type in both cases.
    return (item["type"].startswith("library-")
            or item["id"].startswith(LIBRARY_PREFIX))


def catalog_id(item):
    """Return the identifier of an item in the catalog, or "" if unknown."""
    return item["catalogId"] or ("" if is_in_library(item) else item["id"])


def find_related(backend, item, relation, callback):
    """Find the album or the artists of a song, or the artists of an album.

    Args:
        backend: Where the requests are made.
        item: Song or album.
        relation: "albums" or "artists".
        callback: Function that receives the items, and an error or "".
    """
    kind = "albums" if item["type"] in ALBUM_TYPES else "songs"
    requests = []
    # The albums of the library may not have all their songs.
    if catalog_id(item):
        requests.append((
            f"/v1/catalog/{{storefront}}/{kind}/{catalog_id(item)}/{relation}",
            {}))
    if is_in_library(item):
        requests.append((
            f"/v1/me/library/{kind}/{item['id']}/{relation}",
            # Only the artists of the catalog have pictures.
            {"include": "catalog"} if relation == "artists" else {}))

    def ask(last_error=""):
        if not requests:
            callback([], last_error)
            return
        backend.request(*requests.pop(0), on_reply)

    def on_reply(reply):
        if reply.get("items"):
            callback(reply["items"], "")
        else:
            ask(reply.get("error", ""))

    ask()

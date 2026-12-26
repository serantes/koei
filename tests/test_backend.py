"""Tests of the bridge with a real web page and a fake MusicKit."""

from pathlib import Path

import pytest
from PySide6.QtCore import QUrl

from koei.backend import Backend

PAGE = Path(__file__).with_name("fake_player.html")
TIMEOUT = 30000


@pytest.fixture
def web(qtbot):
    """Return a backend whose page is ready."""
    backend = Backend(QUrl.fromLocalFile(str(PAGE)).toString())
    with qtbot.waitSignal(backend.ready, timeout=TIMEOUT) as ready:
        pass
    assert ready.args == [True]
    yield backend
    backend.blockSignals(True)
    backend.shutdown()


def test_playback(qtbot, web):
    """Songs start, with their catalog version if needed, and pause."""
    web.command("playSongs", ["i.1", "i.2"], ["1", "2"], 1)
    qtbot.waitUntil(web.is_playing, timeout=TIMEOUT)
    assert web.state["item"]["title"] == "Song 2"
    web.toggle()
    qtbot.waitUntil(lambda: not web.is_playing(), timeout=TIMEOUT)
    web.command("volume", 0.25)
    qtbot.waitUntil(lambda: web.state["volume"] == 0.25, timeout=TIMEOUT)


def test_requests(qtbot, web):
    """Replies and errors reach the callback of their request."""
    replies = []
    web.request("/v1/{storefront}/search", {"term": 'a "b"'}, replies.append)
    qtbot.waitUntil(lambda: len(replies) == 1, timeout=TIMEOUT)
    assert replies[0]["items"][0]["id"] == "/v1/es/search"
    assert replies[0]["items"][0]["title"] == 'a "b"'
    assert replies[0]["next"] == "/next?offset=25"
    web.request("/fail", {}, replies.append)
    qtbot.waitUntil(lambda: len(replies) == 2, timeout=TIMEOUT)
    assert replies[1]["error"] == "Not found"


def test_command_error(qtbot, web):
    """A command that fails is reported."""
    with qtbot.waitSignal(web.failed, timeout=TIMEOUT) as failed:
        web.command("playSongs", ["i.1"], ["i.1"], 0)
    assert failed.args == ["Unknown song"]


def test_reload_answers_pending_requests(qtbot, web):
    """Requests lost when the page is loaded again end with an error."""
    replies = []
    web.pending[99] = replies.append
    web.page.triggerAction(web.page.WebAction.Reload)
    qtbot.waitUntil(lambda: bool(replies), timeout=TIMEOUT)
    assert replies == [{"error": "The page was reloaded"}]

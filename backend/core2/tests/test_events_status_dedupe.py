"""SSE status events only repeat for actual changes; reconnect gets a snapshot."""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from server.events import EventHub  # noqa: E402


def make_hub():
    return EventHub(None, None, None, None, None, None, None)


def test_identical_status_emitted_only_once():
    hub = make_hub()
    client = asyncio.Queue(maxsize=32)
    hub.clients.add(client)
    hub.publish_status({"running": False, "queue": 0})
    hub.publish_status({"running": False, "queue": 0})
    assert client.qsize() == 1
    assert client.get_nowait().splitlines() == [
        b"id: 1",
        b"event: durum",
        b'data: {"running": false, "queue": 0}',
        b"",
    ]
    assert hub.status_latest == '{"running": false, "queue": 0}'


def test_changed_status_is_published():
    hub = make_hub()
    client = asyncio.Queue(maxsize=32)
    hub.clients.add(client)
    hub.publish_status({"running": False})
    hub.publish_status({"running": True})
    assert client.qsize() == 2
    assert b'"running": true' in client.get_nowait() + client.get_nowait()


def test_existing_slow_consumer_backpressure_still_disconnects():
    hub = make_hub()
    client = asyncio.Queue(maxsize=1)
    hub.clients.add(client)
    hub.publish_status({"running": False})
    hub.publish_status({"running": True})
    assert client not in hub.clients
    assert client.get_nowait() is None



def test_cached_status_frame_is_valid_sse_and_matches_status_payload():
    hub = make_hub()
    assert hub.cached_status_frame() is None
    hub.publish_status({"running": False, "queue": 0})
    frame = hub.cached_status_frame()
    assert frame is not None
    assert frame.splitlines() == [
        b"id: 1",
        b"event: durum",
        b'data: {"running": false, "queue": 0}',
        b"",
    ]
    assert b"\\\\n" not in frame


def test_event_sequence_advances_only_for_actual_broadcasts():
    hub = make_hub()
    client = asyncio.Queue(maxsize=32)
    hub.clients.add(client)
    hub.publish_status({"running": False})
    hub.publish_status({"running": False})
    hub.publish("invalidate", {"name": "galeri", "revision": 1})
    assert hub.sequence == 2
    first = client.get_nowait()
    second = client.get_nowait()
    assert first.splitlines()[:2] == [b"id: 1", b"event: durum"]
    assert second.splitlines()[:2] == [b"id: 2", b"event: invalidate"]

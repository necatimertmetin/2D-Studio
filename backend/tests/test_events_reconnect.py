import unittest
from unittest.mock import Mock, patch

from server.events import EventHub


class ReconnectTests(unittest.TestCase):
    def test_reconnect_receives_sync_and_current_status(self):
        hub = EventHub(None, None, None, None, None, None, None)

        class Response:
            def __init__(self):
                self.frames = []

            async def prepare(self, request):
                pass

            async def write(self, frame):
                self.frames.append(frame)
                if b"event: durum" in frame:
                    hub.closed = True

        def skip_task(coroutine):
            coroutine.close()
            return Mock(done=Mock(return_value=False))

        async def immediate(awaitable, timeout):
            return await awaitable

        with patch("server.events.asyncio.create_task", side_effect=skip_task), \
                patch("server.events.asyncio.wait_for", side_effect=immediate):
            for running in (True, False):
                hub.closed = False
                hub.publish_status({"running": running})
                response = Response()
                with patch("server.events.web.StreamResponse", return_value=response):
                    with self.assertRaises(StopIteration):
                        hub.connect(None).send(None)
                frames = b"".join(response.frames)
                self.assertIn(b"event: sync", frames)
                self.assertIn(b'"running": ' + (b"true" if running else b"false"), frames)

import io
import unittest
import wave
from unittest.mock import AsyncMock, Mock, patch

from aiohttp import FormData, web
from aiohttp.test_utils import TestClient, TestServer

from twod import api, context, tasks


class AudioInputTests(unittest.IsolatedAsyncioTestCase):
    async def test_audio_upload_becomes_wav_input(self):
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16000)
            wav.writeframes(bytes(3200))
        form = FormData()
        form.add_field("audio", buffer.getvalue(), filename="voice.wav", content_type="audio/wav")
        form.add_field("text", "Sesi analiz et")
        app = web.Application()
        app[tasks.RUNNER] = Mock(pause_for_chat=Mock(return_value=None))
        app.router.add_post("/send", api.send)
        with patch.object(api.agent, "is_busy", return_value=False), patch.object(
            api.agent, "start_turn", new_callable=AsyncMock
        ) as start:
            async with TestClient(TestServer(app)) as client:
                response = await client.post("/send", data=form)
                self.assertEqual(response.status, 200)
            audio = start.call_args.kwargs["audio_clip"]
            self.assertTrue(audio.startswith(b"RIFF"))
            content = context.latest_user_content("Analiz et", [], True, audio=audio)
            self.assertEqual(content[-1]["type"], "input_audio")
            self.assertEqual(content[-1]["input_audio"]["format"], "wav")

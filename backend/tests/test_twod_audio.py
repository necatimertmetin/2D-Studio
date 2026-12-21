import unittest
from unittest.mock import AsyncMock, patch

from twod import agent, audio, image


class AudioDraftTests(unittest.IsolatedAsyncioTestCase):
    def test_audio_routes(self):
        self.assertEqual(agent._context_route("Bir enstrümantal prompt yaz", {}, [])[0], "audio")
        self.assertEqual(agent._context_route("Beğendiğim müziğe albüm kapağı yap", {}, [])[0], "full")

    def test_sound_draft(self):
        with patch.object(audio.store, "save_draft", return_value={"id": "D1", "version": 1}) as save:
            result, _ = audio.save_audio_prompt({"kind": "sound", "title": "Rain", "prompt": "Soft rain"}, 0)
        self.assertIn("D1", result)
        self.assertEqual(save.call_args.args[0]["audio_kind"], "sound")

    async def test_sound_cannot_queue_as_music(self):
        with patch.object(audio.store, "get_draft", return_value={"kind": "audio", "audio_kind": "sound"}):
            result, _ = await audio.queue_audio({"draft_id": "D1"})
        self.assertTrue(result.startswith("Error"))

    async def test_song_queue(self):
        draft = {"id": "D1", "kind": "audio", "audio_kind": "song", "title": "Night",
                 "prompt": "Dance pop", "lyrics": "Gece", "seconds": 30, "bpm": 120, "language": "tr"}
        with (patch.object(audio.store, "get_draft", return_value=draft),
              patch.object(audio, 'internal_draft_request', AsyncMock(return_value={"id": 7, "draft_tokens": ["token"]})) as send,
              patch.object(audio.store, "mark_draft_queued") as mark):
            result, _ = await audio.queue_audio({"draft_id": "D1"})
        self.assertIn("Queued", result)
        self.assertEqual(send.call_args.args[0], "/api/muzik")
        self.assertTrue(send.call_args.kwargs["draft_tracking"])
        mark.assert_called_once_with(draft, ["token"])

    def test_cover_requires_existing_music_track(self):
        with patch.object(audio, "music_gallery", return_value=[]):
            result, _ = image.save_image_prompt({"prompt": "Artwork", "album_track": "../missing"}, 0)
        self.assertTrue(result.startswith("Error"))


if __name__ == "__main__":
    unittest.main()

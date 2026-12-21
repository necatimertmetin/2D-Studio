import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

from generation import music as generation_music
from generation.music import workflow, xl_workflow, XL_MODEL
from server import music


class MusicTests(unittest.TestCase):
    def test_xl_uses_separate_diffusion_model(self):
        graph = xl_workflow("Strings", "", 30, 7, 120, "E minor", "tr", "test")
        self.assertEqual(graph["9"]["inputs"]["unet_name"], XL_MODEL)
        self.assertEqual(graph["2"]["inputs"]["model"], ["9", 0])
        self.assertEqual(graph["3"]["inputs"]["clip"], ["1", 1])
        self.assertEqual(graph["7"]["inputs"]["vae"], ["1", 2])

    def test_workflow(self):
        graph = workflow("Strings", "", 45, 7, 120, "E minor", "tr", "a" * 32)
        self.assertEqual(graph["3"]["inputs"]["lyrics"], "[Instrumental]")
        self.assertEqual(graph["5"]["inputs"]["seconds"], 45)
        self.assertEqual(graph["6"]["inputs"]["seed"], 7)
        self.assertEqual(graph["8"]["inputs"]["filename_prefix"], "audio/studio_music/" + "a" * 32)
        self.assertNotIn("12", graph)

    def test_reference_workflow(self):
        reference = "studio_voice_" + "a" * 32 + ".wav"
        for make_graph in (workflow, xl_workflow):
            graph = make_graph("Strings", "Words", 30, 7, 120, "E minor", "tr", "test", reference=reference)
            self.assertFalse(graph["3"]["inputs"]["generate_audio_codes"])
            self.assertEqual(graph["10"]["inputs"]["audio"], reference)
            self.assertEqual(graph["11"]["inputs"]["vae"], ["1", 2])
            self.assertEqual(graph["6"]["inputs"]["positive"], ["12", 0])

    def test_reference_path_rejects_traversal(self):
        with self.assertRaises(ValueError):
            generation_music.voice_path("../secret.wav")

    def test_file_names(self):
        self.assertTrue(music.FILE.fullmatch("a" * 32 + "_00001.mp3"))
        self.assertFalse(music.FILE.fullmatch("../secret.flac"))

    def test_restart_after_music(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp)
            directory = output / "audio" / "studio_music"
            directory.mkdir(parents=True)
            (directory / "test_00001.mp3").touch()
            result = {"8": {"audio": [{"subfolder": "audio/studio_music", "filename": "test_00001.mp3"}]}}
            with (patch.object(generation_music, "CIKTI", output), patch.object(generation_music, "DIRECTORY", directory),
                  patch.object(generation_music.engine, 'submit_and_wait', return_value=result),
                  patch.object(generation_music, 'write_output_metadata'),
                  patch.object(generation_music, 'fetch_comfy_queue', side_effect=[True, True, False]) as queue,
                  patch.object(generation_music.time, "sleep") as sleep,
                  patch.object(generation_music, 'restart_comfy_process') as restart,
                  patch.object(generation_music, 'start_background_job', side_effect=lambda _, run: run())):
                generation_music.run_queued_music("Strings", "", 30, 7, 120, "E minor", "tr", "test")
            self.assertEqual(queue.call_count, 3)
            sleep.assert_called_once_with(2)
            restart.assert_called_once_with()


class MusicRouteTests(unittest.IsolatedAsyncioTestCase):
    async def test_queue(self):
        request = type("Request", (), {"headers": {}, "json": AsyncMock(return_value={
            "description": "Fantasy score", "seconds": 30, "bpm": 120,
        })})()
        with (patch.object(music, 'available_music_models', return_value=[{"id": "ace_xl", "available": True}]),
              patch.object(music, 'enqueue_job', return_value=42) as enqueue):
            response = await music.queue_music(request)
        self.assertEqual(response.status, 200)
        self.assertEqual(enqueue.call_args.args[2]["ad"], "muzik")

    async def test_invalid_duration(self):
        request = type("Request", (), {"headers": {}, "json": AsyncMock(return_value={
            "description": "Fantasy score", "seconds": -1,
        })})()
        with patch.object(music, 'enqueue_job') as enqueue:
            response = await music.queue_music(request)
        self.assertEqual(response.status, 400)
        enqueue.assert_not_called()

    async def test_invalid_reference(self):
        request = type("Request", (), {"headers": {}, "json": AsyncMock(return_value={
            "description": "Fantasy score", "voice": {"method": "reference", "reference_audio_id": "../secret.wav"},
        })})()
        with patch.object(music, 'available_music_models', return_value=[{"id": "ace_xl", "available": True}]), patch.object(music, 'enqueue_job') as enqueue:
            response = await music.queue_music(request)
            self.assertEqual(response.status, 400)
            enqueue.assert_not_called()


if __name__ == "__main__":
    unittest.main()

from io import BytesIO
from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch

from aiohttp import web
from PIL import Image

from media.gallery import serve_cover
from studio_processes import start_backend


class StartupPathTests(unittest.TestCase):
    def test_backend_receives_core_source_path(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "user").mkdir()
            project = root / "2D Studio"
            with patch.dict(os.environ, {"PYTHONPATH": "existing"}), \
                 patch("studio_processes.comfy_python", return_value=Path("python")), \
                 patch("studio_processes.llm_environment", return_value={}), \
                 patch("studio_processes.media_path", return_value=""), \
                 patch("studio_processes.subprocess.Popen") as process:
                start_backend(root, project)
            env = process.call_args.kwargs["env"]
            self.assertEqual(env["PYTHONPATH"].split(os.pathsep)[0], str(project / "backend/core2/src"))
            self.assertEqual(env["STUDIO_CORE_SYSTEM_OVERVIEW"], "1")


class AudioThumbnailTests(unittest.IsolatedAsyncioTestCase):
    async def test_audio_without_artwork_returns_not_found(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "song.mp3"
            source.touch()
            with patch("media.gallery.audio_covers.read_art", return_value=b""):
                with self.assertRaises(web.HTTPNotFound):
                    await serve_cover(source, Path(directory) / "cover.jpg")

    async def test_embedded_artwork_is_used(self):
        image = BytesIO()
        Image.new("RGB", (32, 32)).save(image, "JPEG")
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "song.mp3"
            source.touch()
            target = Path(directory) / "cover.jpg"
            with patch("media.gallery.audio_covers.read_art", return_value=image.getvalue()):
                await serve_cover(source, target)
            with Image.open(target) as result:
                self.assertEqual(result.format, "JPEG")

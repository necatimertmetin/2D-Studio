import tempfile
import unittest
from pathlib import Path

from core.state import read_output_metadata


class OutputDetailsTests(unittest.TestCase):
    def test_sidecar_written_after_first_read(self):
        with tempfile.TemporaryDirectory() as directory:
            audio = Path(directory) / "track.mp3"
            audio.write_bytes(b"audio")
            self.assertIsNone(read_output_metadata(audio))
            audio.with_suffix(".zincir.json").write_text('{"title": "Track"}', encoding="utf-8")
            self.assertEqual(read_output_metadata(audio)["title"], "Track")

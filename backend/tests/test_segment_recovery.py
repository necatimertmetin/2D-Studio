import tempfile
import unittest
from pathlib import Path

from generation.engine import segment_is_ready


class PartRecoveryTests(unittest.TestCase):
    def test_only_completed_parts_are_reused(self):
        with tempfile.TemporaryDirectory() as directory:
            part = Path(directory) / "p01"
            part.mkdir()
            (part / "0000.png").write_bytes(b"frame")
            self.assertFalse(segment_is_ready(part))
            (part / "tamam").touch()
            self.assertTrue(segment_is_ready(part))

    def test_incomplete_archive_is_not_silently_reused(self):
        with tempfile.TemporaryDirectory() as directory:
            part = Path(directory) / "p01"
            part.mkdir()
            (part / "tamam").touch()
            with self.assertRaises(RuntimeError):
                segment_is_ready(part)
            (part / "0000.png").write_bytes(b"frame")
            (part / "kare_sayisi").write_text("20")
            with self.assertRaises(RuntimeError):
                segment_is_ready(part)
            (part.parent / "p01.mp4").write_bytes(b"video")
            self.assertTrue(segment_is_ready(part))

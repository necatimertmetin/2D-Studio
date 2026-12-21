"""Unit tests for the SSE file revision fingerprint (no GPU required)."""
import tempfile
import unittest
from pathlib import Path

from server.events import fingerprint, media_fingerprints


class FingerprintTests(unittest.TestCase):
    def test_media_scan_matches_separate_fingerprints(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for directory in ("", "muzik", "_cop", "zincir", "muzik/temp"):
                folder = root / directory
                folder.mkdir(parents=True, exist_ok=True)
                for name in ("track.mp3", "track.zincir.json", "image.png"):
                    (folder / name).write_text(name, encoding="utf-8")
            media, audio = media_fingerprints(root)
            self.assertEqual(media, fingerprint(root, ("_cop",)))
            self.assertEqual(audio, fingerprint(root, ("_cop", "zincir", "temp", "tmp"), True))
            (root / "muzik" / "track.mp3").write_text("changed audio", encoding="utf-8")
            changed_media, changed_audio = media_fingerprints(root)
            self.assertNotEqual(media, changed_media)
            self.assertNotEqual(audio, changed_audio)

    def test_stable_when_files_do_not_change(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "a.txt").write_text("one", encoding="utf-8")
            (root / "b.txt").write_text("two", encoding="utf-8")
            self.assertEqual(fingerprint(root), fingerprint(root))
            self.assertEqual(fingerprint(root)[0], 2)

    def test_changes_additions_and_removals(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            a = root / "a.txt"
            a.write_text("a", encoding="utf-8")
            first = fingerprint(root)
            a.write_text("longer", encoding="utf-8")
            second = fingerprint(root)
            self.assertNotEqual(first, second)
            b = root / "b.txt"
            b.write_text("b", encoding="utf-8")
            self.assertNotEqual(second, fingerprint(root))
            b.unlink()
            self.assertEqual(second, fingerprint(root))

    def test_exclusion_preserves_revision(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            trash = root / "_cop"
            trash.mkdir()
            (trash / "x").write_text("secret", encoding="utf-8")
            before = fingerprint(root, ("_cop",))
            (trash / "x").write_text("different", encoding="utf-8")
            self.assertEqual(before, fingerprint(root, ("_cop",)))
            self.assertNotEqual(before, fingerprint(root))

    def test_missing_directory(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "missing"
            self.assertEqual(fingerprint(root)[0], 0)
            self.assertEqual(fingerprint(root), fingerprint(root))


if __name__ == "__main__":
    unittest.main()

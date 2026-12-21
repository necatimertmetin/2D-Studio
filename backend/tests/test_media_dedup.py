import tempfile
import unittest
from pathlib import Path

from media.dedup import unique_indices


class MediaDedupTests(unittest.TestCase):
    def test_identical_content_is_listed_once(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = [Path(directory) / name for name in ("first.png", "copy.png", "other.png", "missing.png")]
            for path, data in zip(paths, (b"same", b"same", b"diff")):
                path.write_bytes(data)
            self.assertEqual(list(unique_indices(paths)), [0, 2, 3])

    def test_distinct_media_with_same_size_are_kept(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = [Path(directory) / name for name in ("a.mp4", "b.mp4", "c.wav")]
            for path, data in zip(paths, (b"one", b"two", b"one")):
                path.write_bytes(data)
            self.assertEqual(list(unique_indices(paths)), [0, 1])

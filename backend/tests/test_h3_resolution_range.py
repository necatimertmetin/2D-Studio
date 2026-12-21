import unittest

from generation import h3
from twod import video


class H3ResolutionRangeTest(unittest.TestCase):
    def test_default_is_exposed(self):
        self.assertEqual(h3.available_options()["varsayilan"], h3.VARSAYILAN_MP)

    def test_large_resolution_dimensions_are_aligned(self):
        mp = 12
        width, height = h3.frame_dimensions(16, 9, mp)
        self.assertEqual((width % 32, height % 32), (0, 0))
        self.assertLess(abs(width * height / 1_000_000 - mp), 0.2)

    def test_long_clip_can_be_saved(self):
        from unittest.mock import patch
        with patch.object(video, "_library_entry", return_value={"id": "a"}), \
             patch.object(video.store, "save_draft", return_value={"id": "D1", "version": 1}) as save:
            _, draft = video.save_video_prompt({"start_image": "a", "clip_seconds": 30,
                                               "clips": [{"action": "Motion", "soundscape": "Wind"}]}, 1)
        self.assertIsNotNone(draft)
        self.assertEqual(save.call_args.args[0]["clip_seconds"], 30)

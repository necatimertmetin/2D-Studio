import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from twod import image, presets


class ProductionPresetsTest(unittest.TestCase):
    def test_guidance_tracks_sidebar(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(presets, "PATH", Path(folder) / "presets.json"):
            values = dict(presets.DEFAULTS, image_mp=2, video_mp=0.8, image_ratio="3:4")
            presets.save(values)
            self.assertEqual(presets.image_mp(), 2)
            self.assertEqual(presets.video_mp(), 0.8)
            self.assertIn("600\u20132000", presets.guidance())
            self.assertIn("400\u20131400", presets.guidance())
            self.assertIn("3:4", presets.guidance())
            with self.assertRaises(ValueError):
                presets.save(dict(values, image_mp=-1))

    def test_repeated_phrases_rejected(self):
        self.assertIn("repeats", image.prompt_length_error("soft focus background, " * 4, "Draw a room"))
        self.assertIsNone(image.prompt_length_error("a" * 600, "Draw a room"))

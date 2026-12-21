import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from generation import engine
from twod import presets


class KreaResolutionTest(unittest.TestCase):
    def test_default_and_explicit_resolution(self):
        with TemporaryDirectory() as directory, patch.object(presets, "PATH", Path(directory) / "presets.json"):
            default = engine.krea_image_dimensions("3:4")
        self.assertAlmostEqual(default[0] * default[1] / 1e6, 6, delta=0.2)
        explicit = engine.krea_image_dimensions("3:4", 2)
        self.assertAlmostEqual(explicit[0] * explicit[1] / 1e6, 2, delta=0.15)
        self.assertEqual(engine.krea_image_dimensions("3:4_3mp"), engine.image_dimensions("3:4_3mp"))

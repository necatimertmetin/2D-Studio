import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jobs import calibration


class CalibrationTests(unittest.TestCase):
    def test_matches_model_mode_and_scales_work(self):
        query = {"kind": "image", "model": "zimage", "mode": "text", "mp": 2, "steps": 8, "tokens": 0}
        samples = [
            {"features": dict(query, model="krea"), "seconds": 900},
            {"features": dict(query, mode="edit"), "seconds": 800},
            {"features": dict(query, mp=1), "seconds": 50},
        ]
        self.assertEqual(calibration.predict(query, samples), 90)
        self.assertIsNone(calibration.predict(dict(query, model="missing"), samples))

    def test_bad_samples_are_ignored(self):
        query = {"kind": "audio", "model": "ace", "mode": "music", "seconds": 30, "steps": 8}
        self.assertIsNone(calibration.predict(query, [{"features": query, "seconds": float("nan")},
                                                      {"features": dict(query, seconds=0), "seconds": 20}]))

    def test_journal_filters_hardware_and_reports_error(self):
        row = {"yap": {"ad": "muzik", "model": "ace", "seconds": 30, "description": "piano"}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "timings.jsonl"
            with patch.object(calibration, "journal_path", return_value=path), \
                 patch.object(calibration, "hardware_key", return_value="gpu-a"):
                calibration.record(row, 100, 80)
                self.assertEqual(calibration.estimate(row), 100)
                self.assertEqual(calibration.accuracy()[0]["median_error_pct"], 20)
                with patch.object(calibration, "hardware_key", return_value="gpu-b"):
                    self.assertIsNone(calibration.estimate(row))

    def test_h3_uses_its_own_estimator(self):
        row = {"yap": {"ad": "zincir"}, "ayar": {"model": "h3", "parcalar": [{"en": "scene"}]}}
        self.assertIsNone(calibration.features(row))

    def test_krea_avoids_extrapolating_across_vram_threshold(self):
        query = {"kind": "image", "model": "krea", "mode": "text", "mp": 8, "steps": 8}
        self.assertIsNone(calibration.predict(query, [{"features": dict(query, mp=2), "seconds": 40}]))


if __name__ == "__main__":
    unittest.main()

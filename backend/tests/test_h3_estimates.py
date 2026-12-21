import unittest
from unittest.mock import patch

from jobs import estimates


class H3EstimateTests(unittest.TestCase):
    def test_each_part_pays_conditioning_cost(self):
        rows = [{"sonuc": "tamam", "mp": 1, "sn": 10, "toplam_sn": 180,
                 "asama": {"1": 60, "2": 90, "3": 20}}]
        with patch.object(estimates, '_h3_measurements', return_value=rows):
            with patch("generation.h3.SPECS") as specs:
                specs.stat.return_value.st_mtime_ns = 1
                self.assertEqual(estimates.estimate_h3_time(1, 20, [10, 10]), 360)
                self.assertEqual(estimates.estimate_h3_time(1, 10), 180)

    def test_failed_and_partial_measurements_are_ignored(self):
        rows = [{"sonuc": "hata", "mp": 1, "sn": 10, "toplam_sn": 20},
                {"sonuc": "tamam", "kismi": True, "mp": 1, "sn": 10, "toplam_sn": 20}]
        with patch.object(estimates, '_h3_measurements', return_value=rows), patch("generation.h3.SPECS") as specs:
            specs.stat.return_value.st_mtime_ns = 1
            self.assertIsNone(estimates.estimate_h3_time(1, 10))

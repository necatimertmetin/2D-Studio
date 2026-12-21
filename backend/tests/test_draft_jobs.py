import unittest
from unittest.mock import patch

from twod import draft_jobs


class DraftJobStatusTest(unittest.TestCase):
    def test_exact_revision_receipts_and_active_jobs(self):
        running = {"id": 2, "tur": "duzenle", "takip": "two", "draft_job": True}
        waiting = {"id": 3, "tur": "zincir", "takip": "three", "draft_job": True}
        unrelated = {"id": 4, "tur": "duzenle", "takip": "unrelated"}
        receipts = {
            "one": {"state": "completed", "cikti": "duzenle/a.png"},
            "cancel": {"state": "cancelled", "hata": "Cancelled."},
            "failure": {"state": "failed", "hata": "Failed."},
        }
        cache = {}
        with patch.object(draft_jobs.state, "sira", [waiting, unrelated]), \
             patch.object(draft_jobs.state, "calisan", running), \
             patch.object(draft_jobs.queue, 'read_tracking', side_effect=receipts.get):
            status = draft_jobs.snapshot({
                "D1:1": ["one", "two", "three", "one"],
                "D1:2": ["cancel", "failure", "unrelated"],
            }, cache)
        first = status["D1:1"]
        self.assertEqual(first["total"], 3)
        self.assertEqual(first["completed"], 1)
        self.assertEqual(first["waiting"], 1)
        self.assertEqual(first["running"]["id"], 2)
        self.assertEqual(first["outputs"], ["duzenle/a.png"])
        second = status["D1:2"]
        self.assertEqual(second["failed"], 1)
        self.assertEqual(second["cancelled"], 1)
        self.assertEqual(second["unknown"], 1)
        self.assertFalse(second["outputs"])
        self.assertEqual(set(cache), set(receipts))


if __name__ == "__main__":
    unittest.main()

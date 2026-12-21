"""Isolated archive lifecycle tests; no production GPU or queue access."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from twod import draft_jobs, store


class ArchiveRetentionTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "version": 0, "drafts": {}, "archived_drafts": {},
            "draft_runs": {}, "deleted_draft_ids": [],
        }
        self.jobs = {}
        self.addCleanup(patch.stopall)
        patch.object(store, "_read", side_effect=lambda: copy.deepcopy(self.data)).start()
        patch.object(store.pipeline_engine, 'write_json', side_effect=self.write).start()
        patch.object(draft_jobs, "snapshot", side_effect=lambda runs: {
            key: self.jobs[key] for key in runs if key in self.jobs
        }).start()

    def write(self, _path, data):
        self.data = copy.deepcopy(data)

    def add_card(self, number, archived=False, favorite=False, completed=True):
        draft_id = f"D{number}"
        draft = {"id": draft_id, "version": 1, "updated": number, "favorite": favorite}
        if archived:
            draft["archived_at"] = 100
        self.data["archived_drafts" if archived else "drafts"][draft_id] = draft
        key = f"{draft_id}:1"
        self.data["draft_runs"][key] = [number]
        self.jobs[key] = {
            "total": 1, "completed": int(completed), "waiting": int(not completed),
            "running": None, "unknown": 0, "failed": 0, "cancelled": 0,
        }

    def test_capacity_archives_oldest_success(self):
        for number in range(1, 6):
            self.add_card(number)
        store.auto_archive_drafts()
        self.assertEqual(set(self.data["drafts"]), {"D2", "D3", "D4", "D5"})
        self.assertIn("archived_at", self.data["archived_drafts"]["D1"])
        self.assertIn("D1:1", self.data["draft_runs"])

    def test_capacity_protects_waiting_card(self):
        for number in range(1, 6):
            self.add_card(number, completed=number != 1)
        store.auto_archive_drafts()
        self.assertIn("D1", self.data["drafts"])

    def test_expiration_protects_favorites_and_waiting(self):
        self.add_card(1, archived=True)
        self.add_card(2, archived=True, favorite=True)
        self.add_card(3, archived=True, completed=False)
        store.expire_archived_drafts(now=86499)
        self.assertIn("D1", self.data["archived_drafts"])
        store.expire_archived_drafts(now=86500)
        self.assertEqual(set(self.data["archived_drafts"]), {"D2", "D3"})
        self.assertEqual(self.data["deleted_draft_ids"], ["D1"])
        self.assertNotIn("D1:1", self.data["draft_runs"])

    def test_favorite_persists_through_archive(self):
        self.add_card(1)
        store.set_draft_favorite("D1", 1, True)
        store.set_draft_archived("D1", 1, True)
        self.assertTrue(self.data["archived_drafts"]["D1"]["favorite"])
        store.set_draft_archived("D1", 1, False)
        self.assertTrue(self.data["drafts"]["D1"]["favorite"])
        self.assertNotIn("archived_at", self.data["drafts"]["D1"])

    def test_prune_only_when_all_media_are_missing(self):
        from core import state

        with tempfile.TemporaryDirectory() as directory, patch.object(state, "CIKTI", Path(directory)):
            root = Path(directory)
            for number in range(1, 7):
                self.add_card(number, archived=True, favorite=number == 1, completed=number != 5)
            self.data["archived_drafts"]["D2"]["model"] = "h3"
            self.jobs["D1:1"]["outputs"] = ["gone.png", "gone.wav"]
            self.jobs["D2:1"]["outputs"] = ["video-folder"]
            self.jobs["D3:1"]["outputs"] = ["gone.png", "exists.mp3"]
            self.jobs["D4:1"]["outputs"] = ["../outside.png"]
            self.jobs["D5:1"]["outputs"] = ["gone.png"]
            self.jobs["D6:1"]["outputs"] = []
            (root / "exists.mp3").touch()
            store.prune_missing_archived_outputs()
            self.assertEqual(set(self.data["archived_drafts"]), {"D3", "D4", "D5", "D6"})
            self.assertEqual(self.data["deleted_draft_ids"], ["D1", "D2"])
            self.assertNotIn("D1:1", self.data["draft_runs"])

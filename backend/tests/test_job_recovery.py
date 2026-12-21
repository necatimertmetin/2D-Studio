"""Isolated recovery checks using temporary media and queue files."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from jobs import queue, recovery


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.outputs = self.root / "outputs"
        self.jobs = self.root / "jobs"
        self.outputs.mkdir()
        self.jobs.mkdir()

    def test_legacy_plan_dispatch_preserves_persisted_keys(self):
        plan = {"ad": "ses", "video": "clip.mp4", "tarif": "Rain", "model": "mmaudio", "adim": 12, "perde": 2}
        original = plan.copy()
        with patch.dict(queue.SIRA_ISLERI, {"ses": lambda video, description, model, steps, pitch_shift: (
            video, description, model, steps, pitch_shift
        )}):
            self.assertEqual(queue.get_queued_job(plan)(), ("clip.mp4", "Rain", "mmaudio", 12, 2))
        self.assertEqual(plan, original)

    def test_image_requires_unique_valid_output(self):
        identity = "a" * 32
        row = {"yap": {"ad": "duzenle", "recovery_id": identity}}
        folder = self.outputs / "duzenle"
        folder.mkdir()
        path = folder / f"studio_{identity}_00001_.png"
        path.write_bytes(b"partial")
        self.assertIsNone(recovery.completed_output(row, self.outputs, self.jobs))
        Image.new("RGB", (8, 8)).save(path)
        self.assertEqual(recovery.completed_output(row, self.outputs, self.jobs)[1], "image")
        Image.new("RGB", (8, 8)).save(folder / f"studio_{identity}_00002_.png")
        self.assertIsNone(recovery.completed_output(row, self.outputs, self.jobs))

    def test_music_and_video_require_finished_outputs(self):
        def probe(command, **_kwargs):
            kind = "audio" if command[-1].endswith(".mp3") else "video"
            return SimpleNamespace(returncode=0, stdout=json.dumps({
                "format": {"duration": "1"}, "streams": [{"codec_type": kind}]}))

        self.enterContext(patch.object(recovery.subprocess, "run", side_effect=probe))
        name = "b" * 32
        folder = self.outputs / "audio" / "studio_music"
        folder.mkdir(parents=True)
        (folder / f"{name}_00001.mp3").write_bytes(b"ID3" + bytes(64))
        self.assertEqual(recovery.completed_output({"yap": {"ad": "muzik", "name": name}},
                                                   self.outputs, self.jobs)[1], "audio")
        name = "20261220-123456"
        folder = self.jobs / name
        folder.mkdir()
        (folder / f"{name}.mp4").write_bytes(b"\x00\x00\x00\x18ftypisom" + bytes(32))
        row = {"yap": {"ad": "zincir", "klasor": name}, "ayar": {"parcalar": [{}]}}
        self.assertIsNone(recovery.completed_output(row, self.outputs, self.jobs))
        part = folder / "p01"
        part.mkdir()
        (part / "0000.png").write_bytes(b"frame")
        (part / "tamam").touch()
        self.assertIsNone(recovery.completed_output(row, self.outputs, self.jobs))
        (folder / f"{name}_64fps.mp4").write_bytes(b"\x00\x00\x00\x18ftypisom" + bytes(32))
        self.assertEqual(recovery.completed_output(row, self.outputs, self.jobs), (name, "video"))

    def test_restart_completes_or_holds_without_rerendering(self):
        identity = "c" * 32
        folder = self.outputs / "duzenle"
        folder.mkdir()
        Image.new("RGB", (8, 8)).save(folder / f"studio_{identity}_00001_.png")
        rows = [
            {"id": 1, "baslik": "image", "kapak": None, "queue_state": "running",
             "takip": "a" * 32, "yap": {"ad": "duzenle", "recovery_id": identity}},
            {"id": 2, "baslik": "unknown", "kapak": None, "queue_state": "running",
             "yap": {"ad": "duzenle"}},
        ]
        queue_file = self.root / "queue.json"
        queue_file.write_text(json.dumps(rows))
        inputs = self.root / "inputs"
        inputs.mkdir()
        covers = self.root / "covers"
        covers.mkdir()
        with patch.object(queue, "SIRA_DOSYA", queue_file), patch.object(queue, "SIRA_GIRDI", inputs), \
                patch.object(queue, "KAPAK", covers), patch.object(queue, "CIKTI", self.outputs), \
                patch.object(queue, "ISLER", self.jobs), patch.object(queue, "sira", []), \
                patch.object(queue.runtime_state, "sira_no", 0), patch.object(queue, 'write_output_metadata'), \
                patch.object(queue, 'write_log'):
            queue.load_queue()
            self.assertEqual(queue.read_tracking("a" * 32)["state"], "completed")
            self.assertEqual([row["id"] for row in queue.sira], [2])
            self.assertEqual(queue.sira[0]["recovery"]["state"], "review")

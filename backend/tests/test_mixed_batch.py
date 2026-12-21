import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from PIL import Image

from core import state
from jobs import batch_plan, queue
from server import app


class MixedBatchTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for module, key, value in [
            (queue, "sira", []), (state, "calisan", None), (state, "cpu_calisan", None),
            (state, "sira_no", 0), (queue, "SIRA_DOSYA", self.root / "queue.json"),
            (queue, "SIRA_GIRDI", self.root),
        ]:
            self.enterContext(patch.object(module, key, value))
        self.enterContext(patch.object(state, "sira", queue.sira))
        self.enterContext(patch.object(app, "sira", queue.sira))
        self.enterContext(patch.object(queue, "ISLER", self.root))
        self.enterContext(patch.object(queue, 'write_log'))
        self.enterContext(patch.object(batch_plan, 'list_image_loras', return_value=[]))
        self.enterContext(patch.object(app, 'list_image_loras', return_value=[]))
        self.enterContext(patch.object(app, 'queue_cover', return_value=None))
        self.body = {"isler": [
            {"id": "a", "prompt": "a cup"},
            {"id": "b", "tur": "i2i", "prompt": "blue cup", "kaynak": {"is": "a"}},
            {"id": "c", "tur": "flfva", "prompt": "cup changes color",
             "kaynak": {"is": "a"}, "bitis": {"is": "b"}, "ses": "room tone"}]}

    async def test_manual_stop_is_reported_without_error(self):
        row = {"id": 42, "tur": "zincir", "takip": "a" * 32, "is_": "test", "yap": {"ad": "zincir"}}
        state.calisan = row
        with patch.object(app.pipeline_engine, "request"), patch.object(app, 'save_queue'):
            self.assertEqual((await app.stop_job_request(None)).status, 200)
        self.assertTrue(row["cancel_requested"])
        status = {"hata": "ComfyUI interrupted"}
        with patch.object(queue, "durum", status):
            await self.tick(AsyncMock())
        self.assertIsNone(status["hata"])
        self.assertTrue(status["durduruldu"])
        self.assertEqual(queue.read_tracking(row["takip"])["state"], "cancelled")

    async def test_failed_stop_request_does_not_mark_cancelled(self):
        row = {"id": 42, "tur": "duzenle"}
        state.calisan = row
        with patch.object(app.pipeline_engine, "request", side_effect=OSError("offline")), patch.object(app, 'save_queue'):
            self.assertEqual((await app.stop_job_request(None)).status, 502)
        self.assertNotIn("cancel_requested", row)

    async def test_recovery_choices_release_held_image(self):
        row = {"id": 42, "tur": "duzenle", "yap": {"ad": "duzenle", "recovery_id": "a" * 32},
               "recovery": {"state": "review", "reason": "Interrupted"}}
        queue.sira.append(row)
        request = SimpleNamespace(json=AsyncMock(return_value={"id": 42, "islem": "kurtarma_yeniden"}))
        self.assertEqual((await app.update_queue_request(request)).status, 200)
        self.assertNotIn("recovery", row)
        self.assertNotEqual(row["yap"]["recovery_id"], "a" * 32)

    async def test_persistent_dependencies_and_shared_enqueue(self):
        self.assertEqual(batch_plan.submit(self.body)["adet"], 3)
        a, b, c = queue.sira
        self.assertEqual(a["ayar"]["model"], "krea")
        self.assertEqual(c["ayar"]["sureler"], [5])
        self.assertTrue(c["ayar"]["bitis_var"])
        self.assertEqual(app.queue_aspect_ratio(a), "16:9")
        self.assertEqual(app.queue_aspect_ratio(c), "kaynak")
        self.assertEqual(batch_plan.dependencies(b["yap"]["job"]), "waiting")
        self.assertIsNone(await batch_plan.prepare(c, app.enqueue_image, app.enqueue_video))
        self.assertEqual(json.loads(queue.SIRA_DOSYA.read_text())[1]["yap"], b["yap"])
        concrete = await batch_plan.prepare(a, app.enqueue_image, app.enqueue_video)
        self.assertEqual(concrete["yap"]["ad"], "duzenle")
        self.assertEqual(concrete["takip"], a["takip"])
        path = self.root / "cup.png"
        Image.new("RGB", (32, 32), "red").save(path)
        queue.write_tracking(a["takip"], cikti="cup.png", hata=None)
        with patch.object(state, 'resolve_output_path', return_value=path):
            concrete = await batch_plan.prepare(b, app.enqueue_image, app.enqueue_video)
            self.assertTrue(concrete["yap"]["png"])
            queue.write_tracking(b["takip"], cikti="cup.png", hata=None)
            jobs = self.root / "jobs"
            jobs.mkdir()
            with patch.object(app, "ISLER", jobs), patch.object(queue, "ISLER", jobs), \
                    patch.object(app, 'list_loras', return_value=[]), \
                    patch.object(app, 'lora_notes', return_value={}), \
                    patch.object(app.reference_library, "add_reference"), patch.object(app.pipeline_engine, 'link_library_file'):
                concrete = await batch_plan.prepare(c, app.enqueue_image, app.enqueue_video)
            self.assertEqual(concrete["takip"], c["takip"])
            folder = jobs / concrete["is_"]
            self.assertTrue((folder / "baslangic.png").is_file())
            self.assertTrue((folder / "bitis.png").is_file())
            settings = json.loads((folder / "is.json").read_text(encoding="utf-8"))
            self.assertTrue(settings["bitis_var"])
            self.assertIn("room tone", settings["parcalar"][0]["en"])

    def test_restart_reloads_waiting_jobs_and_receipts(self):
        batch_plan.submit(self.body)
        first, last, _ = queue.sira
        queue.write_tracking(first["takip"], cikti="cup.png", hata=None)
        inputs = self.root / "inputs"
        inputs.mkdir()
        queue.sira.clear()
        with patch.object(queue, "SIRA_GIRDI", inputs), patch.object(queue, "KAPAK", self.root / "covers"):
            queue.load_queue()
        self.assertEqual(queue.sira[0]["takip"], last["takip"])
        self.assertEqual(batch_plan.dependencies(queue.sira[0]["yap"]["job"]), "ready")
        self.assertEqual(len(queue.sira), 2)

    def test_restart_recovers_running_job_and_drops_duplicate_token(self):
        batch_plan.submit(self.body)
        a = queue.sira.pop(0)
        state.calisan = a
        queue.save_queue()
        rows = json.loads(queue.SIRA_DOSYA.read_text())
        self.assertEqual(rows[0]["queue_state"], "running")
        rows.append(dict(rows[0], id=99))
        queue.SIRA_DOSYA.write_text(json.dumps(rows))
        queue.sira.clear()
        state.calisan = None
        inputs = self.root / "inputs"
        inputs.mkdir()
        with patch.object(queue, "SIRA_GIRDI", inputs), patch.object(queue, "KAPAK", self.root / "covers"):
            queue.load_queue()
        self.assertEqual(len(queue.sira), 3)
        self.assertEqual(queue.sira[0]["takip"], a["takip"])
        self.assertEqual(queue.sira[0]["queue_state"], "queued")
        self.assertEqual(state.sira_no, 99)

    def test_failed_dependency(self):
        batch_plan.submit(self.body)
        a, b, _ = queue.sira
        queue.write_tracking(a["takip"], hata="Cancelled.")
        with self.assertRaisesRegex(ValueError, "failed or was cancelled"):
            batch_plan.dependencies(b["yap"]["job"])

    def test_invalid_dependency_is_atomic(self):
        self.body["isler"][1]["kaynak"]["is"] = "c"
        with self.assertRaises(ValueError):
            batch_plan.submit(self.body)
        self.assertFalse(queue.sira)

    def test_ambiguous_parent_not_accepted(self):
        self.body["isler"][0]["adet"] = 2
        with self.assertRaises(ValueError):
            batch_plan.submit(self.body)
        self.assertFalse(queue.sira)

    async def tick(self, prepare):
        with patch.object(queue.asyncio, "sleep", new=AsyncMock(side_effect=[None, asyncio.CancelledError()])), \
                patch.object(queue, 'run_cpu_queue', new=AsyncMock()), \
                patch.object(queue, "is_busy", new=AsyncMock(return_value=False)), \
                patch.object(queue, 'overflow_seconds', return_value=0):
            with self.assertRaises(asyncio.CancelledError):
                await queue.run_queue({"batch_prepare": prepare})

    async def test_closed_gpu_session_does_not_block_next_session(self):
        finished = Mock()
        next_session = Mock()
        finished_id = queue.enqueue_job("qwen", "Finished session", finished)
        next_id = queue.enqueue_job("qwen", "Next session", next_session)
        with patch.object(queue, "close_translator"):
            await self.tick(AsyncMock())
            self.assertEqual(state.calisan["id"], finished_id)
            finished.assert_called_once_with()
            await self.tick(AsyncMock())
        self.assertEqual(state.calisan["id"], next_id)
        next_session.assert_called_once_with()

    async def test_video_completion_uses_original_request(self):
        for mode in ("success", "missing_part", "truncated", "empty", "error", "no_frames", "missing_request", "cancelled"):
            with self.subTest(mode=mode):
                folder = self.root / mode
                folder.mkdir()
                for i in (1, 2):
                    part = folder / f"p{i:02d}"
                    part.mkdir()
                    if i == 1 or mode not in ("missing_part", "truncated"):
                        (part / "tamam").touch()
                    if mode != "no_frames":
                        (part / "0000.png").write_bytes(b"frame")
                (folder / f"{mode}.mp4").write_bytes(b"" if mode == "empty" else b"video")
                (folder / "is.json").write_text(json.dumps({"parcalar": [{}] if mode == "truncated" else [{}, {}]}))
                token = f"{len(list(self.root.iterdir())):032x}"
                state.calisan = {"tur": "zincir", "is_": mode, "takip": token, "batch": True,
                                 "ayar": None if mode == "missing_request" else {"parcalar": [{}, {}]},
                                 "yap": {"ad": "zincir"}, "id": 100}
                if mode == "cancelled":
                    with patch.object(app.pipeline_engine, "request"):
                        self.assertEqual((await app.stop_job_request(None)).status, 200)
                with patch.object(queue, "durum", {"hata": "Interrupted" if mode == "error" else None}):
                    await self.tick(AsyncMock())
                receipt = queue.read_tracking(token)
                self.assertEqual(receipt["cikti"], mode if mode == "success" else None)
                self.assertEqual(bool(receipt["hata"]), mode != "success")
                self.assertEqual(receipt["state"], {"success": "completed", "cancelled": "cancelled"}.get(mode, "failed"))

    def test_restart_does_not_resume_cancel_requested_job(self):
        batch_plan.submit(self.body)
        a = queue.sira.pop(0)
        state.calisan = dict(a, cancel_requested=True)
        queue.save_queue()
        queue.sira.clear()
        state.calisan = None
        inputs = self.root / "inputs"
        inputs.mkdir()
        with patch.object(queue, "SIRA_GIRDI", inputs), patch.object(queue, "KAPAK", self.root / "covers"):
            queue.load_queue()
        self.assertEqual(len(queue.sira), 2)
        self.assertEqual(queue.read_tracking(a["takip"])["state"], "cancelled")

    async def test_worker_reorders_waiting_dependency(self):
        batch_plan.submit(self.body)
        a, b, c = queue.sira
        queue.sira[:] = [b, a, c]
        await self.tick(lambda row: batch_plan.prepare(row, app.enqueue_image, app.enqueue_video))
        self.assertEqual(queue.sira, [a, c, b])
        self.assertEqual(json.loads(queue.SIRA_DOSYA.read_text())[0]["id"], a["id"])

    async def test_worker_propagates_cancel_and_failure(self):
        for cancel in (True, False):
            with self.subTest(cancel=cancel):
                batch_plan.submit(self.body)
                a, b, c = queue.sira
                if cancel:
                    request = SimpleNamespace(json=AsyncMock(return_value={"id": a["id"], "islem": "sil"}))
                    self.assertEqual((await app.update_queue_request(request)).status, 200)
                    self.assertEqual(queue.read_tracking(a["takip"])["state"], "cancelled")
                else:
                    queue.sira.remove(a)
                    queue.write_tracking(a["takip"], hata="GPU failed")
                prepare = lambda row: batch_plan.prepare(row, app.enqueue_image, app.enqueue_video)
                await self.tick(prepare)
                await self.tick(prepare)
                self.assertFalse(queue.sira)
                for row in (b, c):
                    self.assertIn("failed or was cancelled", queue.read_tracking(row["takip"])["hata"])

    async def test_start_failure_records_receipt_and_keeps_next_job(self):
        batch_plan.submit(self.body)
        a, b, c = queue.sira
        concrete = await batch_plan.prepare(a, app.enqueue_image, app.enqueue_video)
        queue.sira[0] = concrete
        def fail():
            raise RuntimeError("start failed")
        concrete["baslat"] = fail
        with patch.object(queue, "close_translator"), patch.object(queue, "baslayanlar", {}), \
                patch.object(queue, "yan", dict(queue.yan)):
            await self.tick(AsyncMock())
        self.assertIsNone(state.calisan)
        self.assertEqual(queue.sira, [b, c])
        self.assertEqual(queue.read_tracking(a["takip"])["state"], "failed")

    async def test_retry_does_not_enqueue_same_job_twice(self):
        batch_plan.submit(self.body)
        a = queue.sira.pop(0)
        concrete = await batch_plan.prepare(a, app.enqueue_image, app.enqueue_video)
        queue.write_tracking(a["takip"], hata="failed")
        request = SimpleNamespace(json=AsyncMock(return_value={"id": a["id"]}))
        with patch.object(app, "baslayanlar", {a["id"]: concrete}), \
                patch.object(app, "SIRA_GIRDI", self.root):
            self.assertEqual((await app.retry_job_request(request)).status, 200)
            self.assertEqual((await app.retry_job_request(request)).status, 409)
        self.assertEqual(len(queue.sira), 3)
        self.assertEqual(queue.read_tracking(a["takip"])["state"], "failed")

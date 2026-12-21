import json
import unittest
from unittest.mock import AsyncMock, patch

from twod import image, video, task_tools, tools


class ProductionToolsTest(unittest.IsolatedAsyncioTestCase):
    def test_image_prompt_length(self):
        self.assertIn("599 characters", image.prompt_length_error("a" * 599, "Draw a room"))
        self.assertIsNone(image.prompt_length_error("a" * 600, "Draw a room"))
        self.assertIsNone(image.prompt_length_error("short", "Kısa prompt yaz"))

    async def test_conversation_image_edit_source(self):
        with patch.object(image.references, "list_references", return_value=[{"id": "A"}]), \
                patch.object(image, 'chat_character_loras', return_value={}), \
                patch.object(image, 'chat_extra_loras', return_value={}), \
                patch.object(image.store, "save_draft", side_effect=lambda fields, **kw: dict(fields, id="D1", version=1)):
            _, draft = image.save_image_prompt({"prompt":"blue cup","aspect":"16:9","source":"A"}, 0)
        self.assertEqual(draft["source"], "A")
        with patch.object(image.store, "get_draft", return_value=draft), \
                patch.object(image.references, "list_references", return_value=[{"id": "A"}]), \
                patch.object(image.references, "reference_path") as path, \
                patch.object(image, "_lora_payload", return_value=None), \
                patch.object(image, "twod_mp", return_value=1), \
                patch.object(image, 'draft_form', side_effect=lambda **kw: kw), \
                patch.object(image, 'internal_draft_request', new_callable=AsyncMock, return_value={"ok": True, "draft_tokens": ["receipt"]}) as send:
            path.return_value.read_bytes.return_value = b"image"
            await image.queue_image({"draft_id":"D1"})
        self.assertEqual(send.call_args.args[1]["gorsel"], b"image")

    async def test_conversation_video_end_image(self):
        entries = {"A":{"id":"A","boyut":(16,9)}, "B":{"id":"B"}}
        with patch.object(video, "_library_entry", side_effect=entries.get), \
                patch.object(video.store, "save_draft", side_effect=lambda fields, **kw: dict(fields, id="D1", version=1)):
            _, draft = video.save_video_prompt({"start_image":"A","end_image":"B","clip_seconds":5,
                "clips":[{"action":"cup turns","soundscape":"room tone"}]}, 0)
        self.assertEqual(draft["end_image"], "B")
        with patch.object(video.store, "get_draft", return_value=draft), \
                patch.object(video, "_library_entry", side_effect=entries.get), \
                patch.object(video.reference_library, "reference_path") as path, \
                patch.object(video, 'draft_form', side_effect=lambda **kw: kw), \
                patch.object(video, 'internal_draft_request', new_callable=AsyncMock, return_value={"ok": True, "draft_tokens": ["receipt"]}) as send:
            path.return_value.read_bytes.return_value = b"image"
            await video.queue_video({"draft_id":"D1"})
        self.assertEqual(send.call_args.args[1]["bitis"], b"image")
        self.assertIn("room tone", json.loads(send.call_args.args[1]["is"])["parcalar"][0]["en"])

    def test_agent_rejects_unowned_end_image(self):
        with patch.object(task_tools, "inventory", return_value={"models":{"h3":{"kind":"video","max_seconds":[9,8]}}}):
            task = {"assets":{"A":{"kind":"reference"}}, "selected":"A"}
            args = {"label":"clip","model":"h3","source":"A","end_image":"B","seconds":5,
                    "clips":[{"action":"turn","soundscape":"quiet"}]}
            with self.assertRaises(ValueError):
                task_tools.production(task,"render_video",args)
            task["assets"]["B"] = {"kind":"reference"}
            self.assertEqual(task_tools.production(task,"render_video",args)["end_image"],"B")

    def test_single_attached_video_reference_is_bound_by_backend(self):
        entries = {"actual": {"id": "actual"}, "other": {"id": "other"}}
        args = {"clip_seconds": 5, "clips": [{"action": "motion", "soundscape": "wind"}]}
        with patch.object(video, "_library_entry", side_effect=entries.get), \
                patch.object(video.store, "save_draft", side_effect=lambda fields, **kw: dict(fields, id="D1", version=1)) as save:
            for start in ({}, {"start_image": "mistyped-hash"}):
                _, draft = video.save_video_prompt({**args, **start}, 0, attached_images=["actual"])
                self.assertEqual(draft["start_image"], "actual")
            _, explicit = video.save_video_prompt({**args, "start_image": "other"}, 0, attached_images=["actual"])
            self.assertEqual(explicit["start_image"], "other")
            for refs, extra in (([], {}), (["actual", "other"], {}), (["actual"], {"revises": "D1"})):
                result, draft = video.save_video_prompt({**args, **extra, "start_image": "invalid"}, 0,
                                                       attached_images=refs)
                self.assertIsNone(draft)
                self.assertTrue(result.startswith("Error"))
            self.assertEqual(save.call_count, 3)

    def test_single_attachment_schema_does_not_require_opaque_id(self):
        params = video.definitions(attached_images=["actual"])[0]["function"]["parameters"]
        self.assertNotIn("start_image", params["required"])
        self.assertIn("complete_request", params["required"])
        other = video.definitions(attached_images=["actual", "other"])[0]["function"]["parameters"]
        self.assertIn("start_image", other["required"])

    async def test_video_queue_requires_verified_receipt(self):
        draft = {"id": "D1", "kind": "video", "start_image": "A", "version": 1,
                 "clip_seconds": 5, "clips": ["prompt"]}
        with patch.object(video.store, "get_draft", return_value=draft), \
                patch.object(video.store, "mark_draft_queued") as mark, \
                patch.object(video, "_library_entry", return_value={"id": "A", "boyut": (16, 9)}), \
                patch.object(video.reference_library, "reference_path") as path, \
                patch.object(video, 'internal_draft_request', new_callable=AsyncMock, return_value={"ok": True}):
            path.return_value.read_bytes.return_value = b"image"
            result, _ = await video.queue_video({"draft_id": "D1"})
        self.assertTrue(result.startswith("Error"))
        mark.assert_not_called()

    async def test_draft_status_reads_current_queue_receipts(self):
        data = {"drafts": {"D1": {"id": "D1", "version": 1, "kind": "image"}}, "archived_drafts": {},
                "draft_runs": {"D1:1": ["receipt"]}}
        with patch.object(tools.store, "load", return_value=data), \
                patch.object(tools.draft_jobs, "snapshot", return_value={"D1:1": {
                    "waiting": 0, "running": None, "completed": 0, "failed": 1, "cancelled": 0, "unknown": 0}}):
            result, _ = await tools.run("draft_status", {"draft_id": "D1"}, {"epoch": 1})
        self.assertIn("**Görsel üretim durumu**", result)
        self.assertIn("- Başarısız · 1", result)
        self.assertNotIn("D1", result)

import asyncio
import base64
import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiohttp import web
from PIL import Image

from core import state
from jobs import queue
from twod import generation_requests, llm, task_tools, tasks, task_control, batch, api as twod_api, agent as twod_agent
from server import app, security


def png_bytes():
    result = io.BytesIO()
    Image.new("RGB", (24, 16), "red").save(result, "PNG")
    return result.getvalue()


def reply(name, **args):
    return llm.Reply(tool_calls=[{"function": {"name": name, "arguments": json.dumps(args)}}])


class TaskTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(directory)
        self.enterContext(patch.object(tasks, "DIR", self.root / "tasks"))
        self.enterContext(patch.object(queue, "SIRA_DOSYA", self.root / "queue.json"))
        self.enterContext(patch.object(state, "sira_no", 0))
        self.enterContext(patch.object(state, "calisan", None))
        self.enterContext(patch.object(state, "yan", dict(state.yan)))
        self.enterContext(patch.object(queue, "yan", state.yan))
        self.enterContext(patch.object(state, "durum", dict(state.durum)))
        self.enterContext(patch.object(queue, "durum", state.durum))
        self.enterContext(patch.dict(state.oturum, durum=None, bitir=False))
        self.enterContext(patch.object(queue, "sira", []))
        self.enterContext(patch.object(state, "sira", queue.sira))
        self.enterContext(patch.object(task_tools, "inventory", return_value={
            "models": {"photo": {"kind": "image", "loras": False},
                       "edit": {"kind": "edit", "loras": True},
                       "h3": {"kind": "video", "max_seconds": [9, 8]}}, "loras": [], "llms": {},
        }))
        self.runner = tasks.Runner()
        self.task = tasks.new_task({"mode": "agent", "text": "A red cup", "generations": 3, "retries": 1})
        self.task["state"] = "running"
        self.runner.tasks[self.task["id"]] = self.task
        self.photo = {"label": "Cup", "model": "photo", "prompt": "A red ceramic cup", "aspect": "16:9"}

    def test_chat_pause_resumes_task_without_losing_directions(self):
        self.assertEqual(self.runner.pause_for_chat(), self.task["id"])
        self.assertEqual(self.task["state"], "paused")
        self.task["directions"].append("Keep the cup on the left")
        self.runner.resume_after_chat(self.task["id"])
        self.assertEqual(self.task["state"], "queued")
        self.assertEqual(self.task["directions"], ["Keep the cup on the left"])
        self.runner.resume_after_chat(self.task["id"])
        self.assertEqual(self.task["state"], "queued")

    def test_chat_does_not_pause_inflight_production(self):
        self.runner.execute(self.task, "render_image", self.photo, [])
        token = self.task["pending"]["token"]
        self.assertIsNone(self.runner.pause_for_chat())
        self.assertEqual(self.task["state"], "running")
        self.assertEqual(self.task["pending"]["token"], token)
        self.assertIsNone(queue.read_tracking(token))

    async def test_queue_draft_while_agent_is_working(self):
        draft = {"id": "D1", "version": 1, "kind": "image"}
        request = SimpleNamespace(json=AsyncMock(return_value={"draft_id": "D1", "version": 1}))
        with patch.object(twod_agent, "is_busy", return_value=True), patch.object(
            twod_api.store, "get_draft", return_value=draft
        ), patch.object(twod_api.image, "queue_image", new_callable=AsyncMock,
                        return_value=("queued", "Sıraya eklendi: D1")) as queue_image, patch.object(
            twod_api.store, "append"
        ):
            response = await twod_api.queue_draft(request)
        self.assertEqual(response.status, 200)
        queue_image.assert_awaited_once_with({"draft_id": "D1"})

    async def test_message_during_task_is_accepted_and_auto_pause_is_scoped(self):
        request = SimpleNamespace(
            content_type="application/json",
            json=AsyncMock(return_value={
                "text": "Why did you choose that light?", "images": [], "interrupt": True,
            }),
            app={tasks.RUNNER: self.runner},
        )
        with patch.object(twod_agent, "is_busy", return_value=False), patch.object(
            twod_agent, "start_turn", new_callable=AsyncMock
        ) as start:
            response = await twod_api.send(request)
        self.assertEqual(response.status, 200)
        self.assertEqual(self.task["state"], "paused")
        self.assertEqual(start.await_args.kwargs["resume_task_id"], self.task["id"])
        self.runner.resume_after_chat(self.task["id"])
        self.assertEqual(self.task["state"], "queued")
        self.assertFalse(self.runner.chat_pending)

    async def test_chat_tools_launch_and_direct_tasks(self):
        turn = {"runner": self.runner, "attached_images": []}
        result, _ = await task_control.run("start_task", {"goal": "Make three lighting tests"}, turn)
        self.assertIn("Task started", result)
        created = next(t for t in self.runner.tasks.values() if t["goal"] == "Make three lighting tests")
        self.assertEqual(created["limits"]["generations"], 8)
        result, _ = await task_control.run("direct_task", {"task_id": created["id"], "instruction": "Warm light"}, turn)
        self.assertIn("updated", result)
        self.assertEqual(created["directions"], ["Warm light"])
        status, _ = await task_control.run("task_status", {}, turn)
        self.assertIn("Warm light", created["directions"])
        self.assertIn(created["id"], status)

    def chat_turn(self):
        return {"epoch": 1, "runner": self.runner, "attached_images": [], "tools_ok": set(),
                "handoff_comfy": False, "drafts": {}, "steps": [], "web_results": [], "notes": [], "images": [],
                "memory_changes": {}, "handoff_due": False}

    async def test_delegated_cup_production_is_exclusive_and_hands_off_gpu(self):
        self.runner.tasks.clear()
        turn = self.chat_turn()
        goal = "Red cup, edit to blue, H3 first-to-last-frame video"
        calls = [
            reply("save_image_prompt", prompt="Red mug", aspect="16:9"),
            reply("queue_image", draft_id="D1", start_now=True),
            reply("start_task", goal=goal),
        ]
        combined = llm.Reply(tool_calls=[call for response in calls for call in response.tool_calls])
        messages = []
        with patch.dict(twod_agent.status, stop=False, state="working"), \
             patch.object(twod_agent.image, "save_image_prompt") as save_image, \
             patch.object(twod_agent.image, "queue_image", new_callable=AsyncMock) as queue_image, \
             patch.object(twod_agent.tools.video, "save_video_prompt") as save_video, \
             patch.object(twod_agent.tools.video, "queue_video", new_callable=AsyncMock) as queue_video:
            await twod_agent._run_tool_calls(combined, messages, turn)
            for name in ("start_task", "start_batch", "save_image_prompt", "queue_image",
                         "save_video_prompt", "queue_video", "release_gpu_for_queue"):
                await twod_agent._run_tool_calls(reply(name, goal=goal, start_now=True), messages, turn)
            save_image.assert_not_called()
            queue_image.assert_not_awaited()
            save_video.assert_not_called()
            queue_video.assert_not_awaited()
            self.assertEqual(turn["tools_ok"], {"start_task"})
            self.assertFalse(turn["handoff_comfy"])
            self.assertFalse(state.oturum["bitir"])
            self.assertEqual(len(self.runner.tasks), 1)
            self.assertEqual(len(list(tasks.DIR.glob("*.json"))), 1)
            self.assertEqual(len(queue.sira), 0)
            self.assertTrue(all("Error:" in note for note in turn["notes"][1:]))

        task = next(iter(self.runner.tasks.values()))
        decisions = iter([
            reply("plan", scenes=["Red cup", "Blue cup", "Transformation"], continuity="Same cup"),
            reply("render_image", **self.photo),
            reply("render_image", label="Blue cup", model="edit", source="I1",
                  prompt="Change the same cup to blue", aspect="16:9"),
            reply("render_video", label="Transformation", model="h3", source="I1", end_image="I2",
                  seconds=5, clips=[{"action": "The cup turns blue", "soundscape": "Quiet room"}]),
            reply("finish", report="Done"),
        ])
        submitted = []
        async def decide(current):
            self.assertFalse(state.oturum["bitir"])
            self.runner.llm_task = current["id"]
            return next(decisions), []

        async def enqueue(current, pending):
            self.assertEqual(current["id"], task["id"])
            self.assertFalse(state.oturum["bitir"])
            self.assertEqual(self.runner.llm_task, task["id"])
            submitted.append((pending["kind"], pending["source"], pending.get("end_image")))
            # Simulate the queue accepting production; no local API/GPU call.

        async def session_cycle(_seconds):
            self.assertTrue(state.oturum["bitir"])
            pending = task["pending"]
            if pending:
                self.assertTrue(pending["submitted"])
                if pending["kind"] == "video":
                    folder = self.root / "video"
                    (folder / "p01").mkdir(parents=True)
                    (folder / "p01" / "tamam").touch()
                    (folder / "video.mp4").touch()
                    path = "video"
                else:
                    path = f"duzenle/cup{len(submitted)}.png"
                queue.write_tracking(pending["token"], cikti=path, hata=None)
                state.oturum["bitir"] = False
            else:
                self.runner.closing = True

        with patch.object(twod_agent, "is_busy", return_value=False), \
             patch.object(self.runner, "decide", side_effect=decide), \
             patch.object(task_tools, "enqueue", side_effect=enqueue), \
             patch.object(state, "ISLER", self.root), \
             patch.dict(state.oturum, durum="acik", bitir=False), \
             patch.object(tasks.asyncio, "sleep", side_effect=session_cycle):
            await self.runner.run()
        self.assertEqual(submitted, [("image", None, None), ("image", "I1", None), ("video", "I1", "I2")])
        self.assertEqual(task["state"], "completed")
        self.assertEqual(task["used"]["generations"], 3)
        self.assertEqual(task["assets"]["V3"]["end_image"], "I2")

    async def test_prior_independent_production_prevents_later_task_launch(self):
        turn = self.chat_turn()
        messages = []
        with patch.dict(twod_agent.status, stop=False), \
             patch.object(twod_agent.image, "queue_image", new_callable=AsyncMock,
                          return_value=("Queued draft D1", "Queued")) as enqueue:
            await twod_agent._run_tool_calls(reply("queue_image", draft_id="D1", start_now=True), messages, turn)
            await twod_agent._run_tool_calls(reply("start_task", goal="Make a cup"), messages, turn)
        enqueue.assert_awaited_once()
        self.assertTrue(turn["handoff_comfy"])
        self.assertEqual(len(self.runner.tasks), 1)
        self.assertIn("Error:", turn["notes"][-1])

    async def test_failed_task_start_does_not_claim_production(self):
        turn = self.chat_turn()
        messages = []
        with patch.dict(twod_agent.status, stop=False), \
             patch.object(twod_agent.image, "queue_image", new_callable=AsyncMock,
                          return_value=("Queued draft D1", "Queued")) as enqueue:
            await twod_agent._run_tool_calls(reply("start_task", goal=""), messages, turn)
            await twod_agent._run_tool_calls(reply("queue_image", draft_id="D1", start_now=True), messages, turn)
        enqueue.assert_awaited_once()
        self.assertTrue(turn["handoff_comfy"])

    async def test_failed_task_persistence_does_not_leave_a_runnable_task(self):
        turn = self.chat_turn()
        with patch.dict(twod_agent.status, stop=False), patch.object(tasks, "save", side_effect=OSError("disk full")):
            await twod_agent._run_tool_calls(reply("start_task", goal="Make a cup"), [], turn)
        self.assertEqual(set(self.runner.tasks), {self.task["id"]})
        self.assertNotIn("start_task", turn["tools_ok"])
        self.assertIn("disk full", turn["notes"][-1])

    def test_budget_and_retry_use_persist_before_queue(self):
        self.runner.execute(self.task, "render_image", self.photo, [])
        saved = json.loads(next(tasks.DIR.glob("*.json")).read_text(encoding="utf-8"))
        self.assertEqual(saved["used"], {"generations": 1, "retries": 0})
        self.assertEqual(saved["pending"]["token"], self.task["pending"]["token"])
        self.runner.execute(self.task, "render_image", self.photo, [])
        self.assertEqual(self.task["used"], {"generations": 2, "retries": 1})
        with self.assertRaisesRegex(ValueError, "Tekrar bütçesi"):
            self.runner.execute(self.task, "render_image", self.photo, [])
        self.assertEqual(self.task["used"], {"generations": 2, "retries": 1})

    async def test_task_loop_uses_persisted_queue_receipt(self):
        decisions = AsyncMock(side_effect=[
            (reply("plan", scenes=["Cup by the window"], continuity="One cup"), []),
            (reply("render_image", **self.photo), []),
            (reply("review", ids=["I1"], observations="Single red cup, consistent light.", best="I1"), ["I1"]),
            (reply("render_video", label="Window", model="h3", source="I1", seconds=2,
                   clips=[{"action": "Curtain moves", "soundscape": "Quiet room"}]), []),
            (reply("finish", report="Görsel ve video hazır."), []),
        ])
        self.enterContext(patch.object(self.runner, "decide", decisions))
        self.enterContext(patch.object(task_tools, "enqueue", new_callable=AsyncMock))
        self.enterContext(patch.object(state, "ISLER", self.root))
        await self.runner.advance(self.task)
        await self.runner.advance(self.task)
        await self.runner.advance(self.task)
        self.assertTrue(self.task["pending"]["submitted"])
        token = self.task["pending"]["token"]
        queue.write_tracking(token, cikti="duzenle/cup.png", hata=None)
        self.runner.collect(self.task)
        await self.runner.advance(self.task)
        await self.runner.advance(self.task)
        self.assertEqual(self.task["selected"], "I1")
        self.assertEqual(self.task["pending"]["source"], "I1")
        public = tasks.snapshot(self.task)["pending"]
        self.assertEqual((public["kind"], public["model"], public["source"]), ("video", "h3", "I1"))
        self.assertNotIn("token", public)
        self.assertNotIn("settings", public)
        folder = self.root / "20261213-182000"
        (folder / "p01").mkdir(parents=True)
        (folder / "p01" / "tamam").touch()
        (folder / f"{folder.name}.mp4").touch()
        queue.write_tracking(self.task["pending"]["token"], cikti=folder.name, hata=None)
        self.runner.collect(self.task)
        await self.runner.advance(self.task)
        self.assertEqual(self.task["state"], "completed")
        self.assertEqual([a["kind"] for a in self.task["assets"].values()], ["image", "video"])

    async def test_restart_recovers_pending_submission_and_direction(self):
        self.runner.execute(self.task, "render_image", self.photo, [])
        self.task["directions"].append("Use softer light")
        tasks.save(self.task)
        token = self.task["pending"]["token"]
        restarted = tasks.Runner()
        self.enterContext(patch.object(restarted, "run", new_callable=AsyncMock))
        await restarted.start(None)
        await restarted.close(None)
        restored = restarted.tasks[self.task["id"]]
        self.assertEqual(restored["pending"]["token"], token)
        self.assertEqual(restored["directions"], ["Use softer light"])
        self.assertEqual(restored["used"]["generations"], 1)

    async def test_pause_and_resume_preserve_task_memory(self):
        self.runner.execute(self.task, "render_image", self.photo, [])
        token = self.task["pending"]["token"]
        request = SimpleNamespace(content_type="application/json", host="localhost", headers={},
                                  app={tasks.RUNNER: self.runner}, match_info={"id": self.task["id"]},
                                  json=AsyncMock(return_value={"action": "pause"}))
        self.assertEqual((await tasks.mutate(request)).status, 200)
        self.assertEqual(self.task["state"], "paused")
        self.assertIsNotNone(queue.read_tracking(token)["hata"])
        self.runner.collect(self.task)
        self.assertTrue(self.task["pending"]["deferred"])
        self.assertNotEqual(self.task["pending"]["token"], token)
        request.json.return_value = {"action": "direct", "text": "Keep the red cup"}
        self.assertEqual((await tasks.mutate(request)).status, 200)
        request.json.return_value = {"action": "resume"}
        self.assertEqual((await tasks.mutate(request)).status, 200)
        self.assertEqual(self.task["state"], "queued")
        self.assertEqual(self.task["directions"], ["Keep the red cup"])
        enqueue = self.enterContext(patch.object(task_tools, "enqueue", new_callable=AsyncMock))
        await self.runner.advance(self.task)
        enqueue.assert_awaited_once()
        self.assertEqual(self.task["used"], {"generations": 1, "retries": 0})

    def test_cancel_running_job_drains_before_receipt(self):
        self.runner.execute(self.task, "render_image", self.photo, [])
        token = self.task["pending"]["token"]
        state.calisan = {"takip": token}
        self.runner.end(self.task, "cancelled", "Cancelled")
        self.assertIsNone(queue.read_tracking(token))
        queue.write_tracking(token, cikti="duzenle/cup.png", hata=None)
        self.runner.collect(self.task)
        self.assertEqual(self.task["state"], "cancelled")
        self.assertIsNone(self.task["pending"])
        self.assertIn("I1", self.task["assets"])

    def test_vision_only_reviews_seen_assets_and_video_uses_last_frame(self):
        self.enterContext(patch.object(state, "ISLER", self.root))
        folder = self.root / "a" / "p01"
        folder.mkdir(parents=True)
        (folder / "tamam").touch()
        (folder / "0001.png").write_bytes(png_bytes())
        (folder / "0099.png").write_bytes(png_bytes())
        self.task["assets"]["V1"] = {"kind": "video", "path": "a", "label": "Cup video"}
        with self.assertRaises(ValueError):
            self.runner.execute(self.task, "review", {"ids": ["V1"], "observations": "red"}, [])
        parts, seen = task_tools.vision_parts(self.task["assets"], ["V1"])
        self.assertEqual(len(parts), 4)
        self.assertEqual(seen, ["V1"])
        self.assertEqual(task_tools.asset_frames(self.task["assets"]["V1"])[-1].name, "0099.png")

    def test_multiclip_spends_one_generation_per_clip(self):
        self.task["assets"]["I1"] = {"kind": "image", "path": "duzenle/cup.png", "label": "Cup"}
        args = {"label": "Sequence", "model": "h3", "source": "I1", "seconds": 4,
                "clips": [{"action": "Steam rises", "soundscape": "Quiet room"}] * 4}
        with self.assertRaisesRegex(ValueError, "Üretim bütçesi"):
            self.runner.execute(self.task, "render_video", args, [])
        args["clips"].pop()
        self.runner.execute(self.task, "render_video", args, [])
        self.assertEqual(self.task["used"]["generations"], 3)
        self.assertIn("overall_soundscape:", self.task["pending"]["settings"]["parcalar"][0]["en"])

    async def test_directing_checkpoint_and_owner_pin_survive_the_next_render(self):
        self.task["assets"]["I1"] = {"kind": "image", "path": "duzenle/cup.png", "label": "Cup"}
        self.task["assets"]["I2"] = {"kind": "image", "path": "duzenle/cup2.png", "label": "Cup 2"}
        self.task["selected"] = "I1"
        request = SimpleNamespace(content_type="application/json", host="localhost", headers={},
                                  app={tasks.RUNNER: self.runner}, match_info={"id": self.task["id"]},
                                  json=AsyncMock(return_value={"action": "pin", "asset": "I2"}))
        self.assertEqual((await tasks.mutate(request)).status, 200)
        decision = {"decision": "Use the wider shot", "reason": "Room for the curtain", "next_action": "Animate the curtain"}
        self.runner.execute(self.task, "checkpoint", decision, [])
        self.runner.execute(self.task, "render_video", {
            "label": "Window", "model": "h3", "seconds": 2,
            "clips": [{"action": "Curtain moves", "soundscape": "Quiet room"}],
        }, [])
        persisted = json.loads(next(tasks.DIR.glob("*.json")).read_text(encoding="utf-8"))
        self.assertEqual(persisted["pinned"], "I2")
        self.assertEqual(persisted["pending"]["source"], "I2")
        self.assertEqual(persisted["checkpoints"], [decision])

    async def test_native_image_route_enqueues_once_and_queue_writes_receipt(self):
        token = "a" * 32
        request = SimpleNamespace(
            remote="127.0.0.1", headers={"X-TwoD-Job": token, "X-TwoD-Key": generation_requests._TRACKING_KEY,
                                         "X-TwoD-Deadline": str(time.time() + 60)},
            post=AsyncMock(return_value={"prompt": "Red cup", "model": "zimage", "boyut": "16:9", "adet": "2"}),
        )
        self.assertEqual((await app.edit_image_request(request)).status, 200)
        self.assertEqual((await app.edit_image_request(request)).status, 200)
        self.assertEqual(len(queue.sira), 1)
        self.assertEqual(queue.sira[0]["takip"], token)
        def produce():
            state.yan.update(sonuc="duzenle/cup.png", hata=None)
        queue.sira[0]["baslat"] = produce
        self.enterContext(patch.object(queue, "is_busy", new=AsyncMock(return_value=False)))
        self.enterContext(patch.object(queue, 'run_cpu_queue', new=AsyncMock()))
        self.enterContext(patch.object(queue, "close_translator"))
        worker = asyncio.create_task(queue.run_queue(None))
        try:
            async with asyncio.timeout(7):
                while queue.read_tracking(token) is None:
                    await asyncio.sleep(0.05)
            self.assertEqual(queue.read_tracking(token), {"cikti": "duzenle/cup.png", "hata": None, "state": "completed"})
        finally:
            worker.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await worker

    async def test_native_video_route_reuses_task_token(self):
        token = "b" * 32
        self.enterContext(patch.object(app, "ISLER", self.root))
        self.enterContext(patch.object(queue, "ISLER", self.root))
        self.enterContext(patch.object(app.reference_library, "add_reference"))
        self.enterContext(patch.object(app.pipeline_engine, 'link_library_file'))
        settings = {"parca_sn": 2, "parca_sayisi": 1, "parcalar": [{"tr": "", "en": "A cup"}],
                    "model": "h3", "mp": 0.6, "renk": 0}
        gorsel = web.FileField("gorsel", "cup.png", io.BytesIO(png_bytes()), "image/png", {})
        request = SimpleNamespace(
            remote="127.0.0.1", headers={"X-TwoD-Job": token, "X-TwoD-Key": generation_requests._TRACKING_KEY,
                                         "X-TwoD-Deadline": str(time.time() + 60)},
            post=AsyncMock(return_value={"is": json.dumps(settings), "gorsel": gorsel}),
        )
        self.assertEqual((await app.start_request(request)).status, 200)
        self.assertEqual((await app.start_request(request)).status, 200)
        self.assertEqual(len(queue.sira), 1)
        self.assertTrue((self.root / queue.sira[0]["is_"] / "baslangic.png").exists())

    def test_rejects_path_as_reference_and_boolean_budget(self):
        with self.assertRaises(ValueError):
            tasks.new_task({"mode": "twod", "images": ["../../secret"]})
        with self.assertRaises(ValueError):
            tasks.new_task({"mode": "twod", "generations": True})


class AutoHandoffTest(unittest.IsolatedAsyncioTestCase):
    async def test_immediate_queue_releases_gpu_only_after_reply_is_saved(self):
        from twod import agent, store
        from twod.llm import Reply

        observed = []
        def fake_append(*_args, **_kwargs):
            observed.append(state.oturum["bitir"])
            return {"version": 1}

        turn = {"handoff_comfy": True, "memory_changes": {}, "drafts": {}, "steps": [], "web_results": [], "notes": []}
        with patch.object(agent, "_wait_for_session", new_callable=AsyncMock), \
             patch.object(agent, "_converse", new_callable=AsyncMock, return_value=(Reply(text="Sıraya alındı."), turn)), \
             patch.object(store, "append", new=fake_append), \
             patch.dict(state.oturum, durum="acik", bitir=False):
            agent.status.update(epoch=1, stop=False)
            await agent._run({"runner": None, "resume_task_id": None})
            self.assertEqual(observed, [False])
            self.assertTrue(state.oturum["bitir"])

    async def test_unsaved_reply_does_not_release_gpu(self):
        from twod import agent, store
        from twod.llm import Reply

        turn = {"handoff_comfy": True, "memory_changes": {}, "drafts": {}, "steps": [], "web_results": [], "notes": []}
        with patch.object(agent, "_wait_for_session", new_callable=AsyncMock), \
             patch.object(agent, "_converse", new_callable=AsyncMock, return_value=(Reply(text="Ready"), turn)), \
             patch.object(store, "append", return_value=None), \
             patch.dict(state.oturum, durum="acik", bitir=False):
            agent.status.update(epoch=1, stop=False)
            await agent._run({"runner": None, "resume_task_id": None})
            self.assertFalse(state.oturum["bitir"])

    async def test_failed_reply_save_does_not_release_gpu(self):
        from twod import agent, store
        from twod.llm import Reply

        turn = {"handoff_comfy": True, "memory_changes": {}, "drafts": {}, "steps": [], "web_results": [], "notes": []}
        with patch.object(agent, "_wait_for_session", new_callable=AsyncMock), \
             patch.object(agent, "_converse", new_callable=AsyncMock, return_value=(Reply(text="Ready"), turn)), \
             patch.object(store, "append", side_effect=OSError("disk full")), \
             patch.dict(state.oturum, durum="acik", bitir=False):
            agent.status.update(epoch=1, stop=False)
            with self.assertRaises(OSError):
                await agent._run({"runner": None, "resume_task_id": None})
            self.assertFalse(state.oturum["bitir"])

    async def test_explicit_release_tool_needs_production_queue(self):
        from twod import tools
        with patch.object(state, "sira", []), patch.object(state, "calisan", None):
            result, _ = await tools.run("release_gpu_for_queue", {}, {"epoch": 1})
            self.assertTrue(result.startswith("Error:"))
        with patch.object(state, "sira", [{"tur": "duzenle"}]), patch.object(state, "calisan", None):
            result, _ = await tools.run("release_gpu_for_queue", {}, {"epoch": 1})
            self.assertIn("handoff scheduled", result)

    async def test_queue_only_keeps_gpu_session_open(self):
        from twod import agent, store
        from twod.llm import Reply

        turn = {"handoff_comfy": False, "memory_changes": {}, "drafts": {}, "steps": [], "web_results": [], "notes": []}
        with patch.object(agent, "_wait_for_session", new_callable=AsyncMock), \
             patch.object(agent, "_converse", new_callable=AsyncMock, return_value=(Reply(text="Kuyrukta."), turn)), \
             patch.object(store, "append", return_value={"version": 1}), \
             patch.dict(state.oturum, durum="acik", bitir=False):
            agent.status.update(epoch=1, stop=False)
            await agent._run({"runner": None, "resume_task_id": None})
            self.assertFalse(state.oturum["bitir"])


class ResumableBatchTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(tasks, "DIR", Path(directory) / "tasks"))
        self.enterContext(patch.object(task_tools, "inventory", return_value={
            "models": {"krea": {"kind": "image", "loras": True}},
            "loras": [], "person_loras": [], "llms": {},
        }))
        self.enterContext(patch.object(batch, "_character_catalog", return_value={}))
        self.runner = tasks.Runner()
        self.task = batch.new_batch("20 different cozy rooms", 5, queue=True, start_now=True)
        self.task["state"] = "running"
        self.runner.tasks[self.task["id"]] = self.task

    def response(self, *names):
        return reply("batch_items", items=[
            {"label": name, "prompt": (
                f"A quiet room called {name} is photographed from the doorway. "
                "Morning light enters through tall windows and falls across a woven rug. "
                "A ceramic cup rests beside an open book on the wooden table. "
                "The armchair has faded blue upholstery and rounded oak legs. "
                "A narrow shelf holds plants in terracotta pots along the back wall. "
                "Dust catches the light above the chair near the window. "
                "The framing keeps the ceiling and floor visible in a balanced composition. "
                "Soft shadows preserve the texture of the linen curtains and plaster. "
                "The photograph uses a natural perspective with restrained colors. "
                "Small brass handles catch a warm highlight on the cabinet."
            ),
             "aspect": "3:4"} for name in names
        ])

    async def test_chunked_planning_and_queue_all_before_handoff(self):
        self.enterContext(patch.object(self.runner, "decide", new_callable=AsyncMock,
                                       side_effect=[
                                           (self.response("A", "B", "C"), []),
                                           (self.response("D", "E"), []),
                                       ]))
        enqueue = self.enterContext(patch.object(task_tools, "enqueue", new_callable=AsyncMock))
        await batch.advance(self.runner, self.task)
        self.assertEqual(batch.summary(self.task)["prepared"], 3)
        self.assertEqual(batch.summary(self.task)["queued"], 0)
        enqueue.assert_not_awaited()
        await batch.advance(self.runner, self.task)
        self.assertEqual(batch.summary(self.task)["prepared"], 5)
        for _ in range(5):
            await batch.advance(self.runner, self.task)
        self.assertEqual(batch.summary(self.task)["queued"], 5)
        self.assertEqual(enqueue.await_count, 5)
        self.assertEqual(len({c.args[1]["token"] for c in enqueue.await_args_list}), 5)
        await batch.advance(self.runner, self.task)
        self.assertEqual(self.task["state"], "completed")

    async def test_restart_preserves_prepared_items_and_submission_token(self):
        batch._accept(self.task, self.response("A", "B", "C"))
        batch._accept(self.task, self.response("D", "E"))
        original = self.task["batch"]["entries"][0]["token"]
        failed_once = False
        async def enqueue(task, pending):
            nonlocal failed_once
            if not failed_once:
                failed_once = True
                raise RuntimeError("connection reset")
        self.enterContext(patch.object(task_tools, "enqueue", side_effect=enqueue))
        await batch.advance(self.runner, self.task)
        self.assertEqual(self.task["batch"]["entries"][0]["state"], "submitting")
        restored = json.loads((tasks.DIR / f"{self.task['id']}.json").read_text(encoding="utf-8"))
        self.assertEqual(restored["batch"]["entries"][0]["token"], original)
        self.assertEqual(restored["batch"]["entries"][0]["state"], "submitting")
        await batch.advance(self.runner, restored)
        self.assertEqual(restored["batch"]["entries"][0]["token"], original)
        self.assertEqual(restored["batch"]["entries"][0]["state"], "queued")

    async def test_chat_start_batch_is_deduplicated(self):
        turn = {"runner": self.runner}
        result, _ = await task_control.run("start_batch", {
            "goal": self.task["goal"], "count": 5, "queue": True, "start_now": True,
        }, turn)
        self.assertIn("Existing batch task", result)
        self.assertEqual(len(self.runner.tasks), 1)

    async def test_failed_batch_can_resume_without_losing_saved_prompts(self):
        batch._accept(self.task, self.response("A"))
        self.task["state"] = "failed"
        tasks.save(self.task)
        result, _ = await task_control.run("control_task", {
            "action": "resume", "task_id": self.task["id"],
        }, {"runner": self.runner})
        self.assertIn("accepted", result)
        self.assertEqual(self.task["state"], "queued")
        self.assertEqual(len(self.task["batch"]["entries"]), 1)

    def test_catalog_resolves_only_unique_character_names(self):
        self.assertEqual(batch._resolved_character(
            "10 different Mira scenes", {"mira_v2": {"name": "Mira", "trigger": "x"}}), "mira_v2")
        self.assertIsNone(batch._resolved_character(
            "Mira and Nora together", {
                "mira": {"name": "Mira", "trigger": "x"},
                "nora": {"name": "Nora", "trigger": "y"}}))


class PrivacyTest(unittest.IsolatedAsyncioTestCase):
    async def test_local_mode_rejects_lan_and_forwarded_requests(self):
        app = web.Application()
        with patch.object(security, "parola", return_value="dummy"):
            security.install_access_guard(app)
        handler = AsyncMock(return_value=web.Response())
        transport = SimpleNamespace(get_extra_info=lambda name: ("192.168.1.10", 80))
        with patch.object(security, "SADECE_EV", True):
            request = SimpleNamespace(remote="192.168.1.20", host="192.168.1.10", headers={}, transport=transport)
            with self.assertRaises(web.HTTPForbidden):
                await app.middlewares[0](request, handler)
            request = SimpleNamespace(remote="127.0.0.1", host="localhost", headers={"X-Forwarded-For": "203.0.113.1"}, transport=None)
            with self.assertRaises(web.HTTPForbidden):
                await app.middlewares[0](request, handler)
        handler.assert_not_awaited()

    async def test_public_requires_password_for_remote_studio_access(self):
        app = web.Application()
        with patch.object(security, "parola", return_value="dummy"):
            security.install_access_guard(app)
        headers = {"Authorization": "Basic " + base64.b64encode(b"zincir:dummy").decode()}
        handler = AsyncMock(return_value=web.Response())
        with patch.object(security, "SADECE_EV", False):
            for path in ("/api/twod/tasks", "/api/twod/history", "/cikti/a.png", "/api/sira", "/api/isler", "/kutuphane/a"):
                request = SimpleNamespace(remote="203.0.113.4", host="public.example", headers=headers,
                                          method="GET", path=path, transport=None, secure=False)
                self.assertEqual((await app.middlewares[0](request, handler)).status, 200, path)
                request.headers = {}
                with self.assertRaises(web.HTTPUnauthorized):
                    await app.middlewares[0](request, handler)
                request.headers = headers
            request.remote = "127.0.0.1"
            request.host = "localhost"
            request.headers = dict(headers, **{"X-Forwarded-For": "203.0.113.4"})
            self.assertEqual((await app.middlewares[0](request, handler)).status, 200)
            request.headers = {}
            with patch.object(security, "SADECE_EV", True):
                request.remote = "203.0.113.4"
                with self.assertRaises(web.HTTPForbidden):
                    await app.middlewares[0](request, handler)
            request.remote = "127.0.0.1"
            self.assertEqual((await app.middlewares[0](request, handler)).status, 200)

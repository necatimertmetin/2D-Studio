"""Isolated runtime tests for the real batch module, without Windows models or GPU deps."""
import asyncio
import importlib.util
import json
import sys
import tempfile
import types
import unittest
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1] / "twod"
_original_modules = {}
_stubs = {}


def register(name, **attrs):
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    _original_modules[name] = sys.modules.get(name)
    _stubs[name] = sys.modules[name] = module
    return module


pkg = register("twod")
pkg.__path__ = [str(HERE)]
register("core", state=SimpleNamespace(oturum={"durum": None, "bitir": False}))
register("lora")
register("lora.catalog", chat_character_loras=lambda: {})
register("llm")
register("llm.api", get_selected_model=lambda: "qwen")
register("jobs")
queue_stub = register("jobs.queue", read_tracking=lambda _: None)
register("twod.context")
register("twod.image", prompt_length_error=lambda prompt, request: None)


@dataclass(frozen=True)
class Profile:
    max_reply_tokens: int = 3072


register("twod.llm", profile_for=lambda _: Profile())
sent = []
model_requests = []


def production(task, name, args, catalog=None):
    if not args.get("prompt") or not args.get("aspect"):
        raise ValueError("missing prompt/aspect")
    return {"kind": "image", "label": args["label"], "source": None, "cost": 1,
            "settings": {"prompt": args["prompt"], "model": args["model"]}}


async def enqueue(task, item):
    sent.append(item["token"])


register("twod.task_tools", inventory=lambda: {"models": {"krea": {"kind": "image", "loras": True}}},
         production=production, field=lambda args, key, limit=4000: str(args[key])[:limit],
         enqueue=enqueue)


def save(task):
    path = Path(task["_path"])
    path.write_text(json.dumps(task), encoding="utf-8")


def event(task, message):
    task["events"].append({"text": message})
    save(task)


def new_task(args):
    return {"id": "test-batch", "goal": args["text"], "mode": "agent", "state": "queued",
            "deadline": 99999999999, "limits": {"minutes": args["minutes"], "generations": args["generations"]},
            "used": {"generations": 0}, "directions": [], "events": [], "pinned": None,
            "rounds": 0}


register("twod.tasks", new_task=new_task, save=save, event=event)
spec = importlib.util.spec_from_file_location("twod.batch", HERE / "batch.py")
batch = importlib.util.module_from_spec(spec)
_original_modules["twod.batch"] = sys.modules.get("twod.batch")
_stubs["twod.batch"] = sys.modules["twod.batch"] = batch
spec.loader.exec_module(batch)
for name, original in _original_modules.items():
    if original is None:
        sys.modules.pop(name, None)
    else:
        sys.modules[name] = original


def response(*labels):
    return SimpleNamespace(stopped=False, tool_calls=[{"function": {
        "name": "batch_items",
        "arguments": json.dumps({"items": [{"label": name, "prompt": f"Photo of {name}",
                                            "aspect": "3:4"} for name in labels]})
    }}])


class FakeRunner:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.finished = None

    def stopped(self, task):
        return task["state"] != "running"

    async def decide(self, task):
        return next(self.replies), []

    def end(self, task, state, report):
        task["state"] = state
        task["report"] = report
        self.finished = report
        save(task)


class BatchRuntimeTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.dict(sys.modules, _stubs))
        sent.clear()
        sys.modules["core"].state.oturum.update(durum=None, bitir=False)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.task = batch.new_batch("Five distinct Mira scenes", 5, queue=True, start_now=True)
        self.task["_path"] = str(Path(self.temp.name) / "checkpoint.json")
        self.task["state"] = "running"

    def test_catalog_resolution_is_unique_and_generic(self):
        people = {"krea2_mira2": {"name": "Mira"}, "krea2_nora": {"name": "Nora"}}
        self.assertEqual(batch._resolved_character("Generate 20 Mira images", people), "krea2_mira2")
        self.assertIsNone(batch._resolved_character("Generate Mira with Nora", people))

    def test_rejects_invalid_counts_and_no_unrequested_queue(self):
        with self.assertRaises(ValueError):
            batch.new_batch("test", 41)
        task = batch.new_batch("Prompts only", 5, queue=False)
        self.assertFalse(task["batch"]["queue"])

    async def test_checkpoint_every_chunk_before_queue(self):
        sys.modules["core"].state.oturum["durum"] = "acik"
        runner = FakeRunner([response("A", "B", "C"), response("D", "E")])
        await batch.advance(runner, self.task)
        self.assertEqual(len(self.task["batch"]["entries"]), 3)
        self.assertEqual(sent, [])
        self.assertFalse(sys.modules["core"].state.oturum["bitir"])
        saved = json.loads(Path(self.task["_path"]).read_text(encoding="utf-8"))
        self.assertEqual(len(saved["batch"]["entries"]), 3)
        await batch.advance(runner, self.task)
        self.assertEqual(len(self.task["batch"]["entries"]), 5)
        for _ in range(5):
            await batch.advance(runner, self.task)
            self.assertFalse(sys.modules["core"].state.oturum["bitir"])
        self.assertEqual(len(set(sent)), 5)
        await batch.advance(runner, self.task)
        self.assertTrue(sys.modules["core"].state.oturum["bitir"])
        self.assertEqual(self.task["state"], "completed")
        self.assertEqual(self.task["used"]["generations"], 5)

    async def test_retry_reuses_persisted_token_after_restart(self):
        batch._accept(self.task, response("A", "B", "C"))
        batch._accept(self.task, response("D", "E"))
        token = self.task["batch"]["entries"][0]["token"]
        original_enqueue = sys.modules["twod.task_tools"].enqueue
        attempts = []
        async def flaky(task, item):
            attempts.append(item["token"])
            if len(attempts) == 1:
                raise OSError("network lost")
        sys.modules["twod.task_tools"].enqueue = flaky
        try:
            runner = FakeRunner([])
            await batch.advance(runner, self.task)
            restored = json.loads(Path(self.task["_path"]).read_text(encoding="utf-8"))
            self.assertEqual(restored["batch"]["entries"][0]["state"], "submitting")
            await batch.advance(runner, restored)
            self.assertEqual(attempts, [token, token])
            self.assertEqual(restored["batch"]["entries"][0]["state"], "queued")
        finally:
            sys.modules["twod.task_tools"].enqueue = original_enqueue

    async def test_duplicate_chunk_rejected_atomically(self):
        batch._accept(self.task, response("A", "B"))
        with self.assertRaises(ValueError):
            batch._accept(self.task, response("C", "A"))
        self.assertEqual(len(self.task["batch"]["entries"]), 2)

    async def test_short_item_keeps_valid_scenes(self):
        def check(prompt, request):
            return "Error: image prompt length is too short" if "of B" in prompt else None

        with patch.object(batch.image, "prompt_length_error", side_effect=check):
            with self.assertRaises(ValueError):
                batch._accept(self.task, response("A", "B", "C"))
        self.assertEqual([entry["op"]["label"] for entry in self.task["batch"]["entries"]], ["A", "C"])

    async def test_failed_receipt_is_not_misreported_as_queued(self):
        sys.modules["core"].state.oturum["durum"] = "acik"
        batch._accept(self.task, response("A", "B", "C"))
        batch._accept(self.task, response("D", "E"))
        original = queue_stub.read_tracking
        queue_stub.read_tracking = lambda _: {"hata": "production failed"}
        try:
            runner = FakeRunner([])
            await batch.advance(runner, self.task)
            self.assertEqual(self.task["state"], "failed")
            self.assertEqual(batch.summary(self.task)["queued"], 0)
            self.assertFalse(sys.modules["core"].state.oturum["bitir"])
        finally:
            queue_stub.read_tracking = original

    async def test_invalid_model_output_reduces_next_chunk_size(self):
        broken = SimpleNamespace(stopped=False, tool_calls=[])
        runner = FakeRunner([broken, response("A", "B")])
        await batch.advance(runner, self.task)
        self.assertEqual(self.task["batch"]["chunk_size"], 2)
        self.assertEqual(self.task["batch"]["errors"], 1)
        await batch.advance(runner, self.task)
        self.assertEqual(len(self.task["batch"]["entries"]), 2)
        self.assertEqual(self.task["batch"]["errors"], 0)

    async def test_queue_only_keeps_gpu_session_open(self):
        self.task["batch"]["start_now"] = False
        runner = FakeRunner([response("A", "B", "C"), response("D", "E")])
        await batch.advance(runner, self.task)
        await batch.advance(runner, self.task)
        for _ in range(5):
            await batch.advance(runner, self.task)
        self.assertFalse(sys.modules["core"].state.oturum["bitir"])
        self.assertEqual(len(sent), 5)

    async def test_prompts_only_never_enqueue(self):
        self.task["batch"]["queue"] = False
        runner = FakeRunner([response("A", "B", "C"), response("D", "E")])
        await batch.advance(runner, self.task)
        await batch.advance(runner, self.task)
        await batch.advance(runner, self.task)
        self.assertEqual(sent, [])
        self.assertEqual(self.task["state"], "completed")


if __name__ == "__main__":
    unittest.main()

"""GPU-free regression tests for chat reasoning and production guards."""
import json
import unittest
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace

from twod import agent, llm


def call(name, **args):
    return {"id": name, "function": {"name": name, "arguments": json.dumps(args)}}


class ReasoningTests(unittest.IsolatedAsyncioTestCase):
    async def test_repetition_retries_without_thinking(self):
        profiles = []

        def stream(_client, _messages, profile, _tools, _choice):
            profiles.append(profile)
            return llm.Reply(looped=True) if len(profiles) == 1 else llm.Reply(text="Hazır.")

        with patch.object(agent, "with_translator", side_effect=lambda fn, _: fn(None)), \
                patch.object(agent, "_stream", side_effect=stream), patch.object(agent, "_check_stop"), \
                patch.object(agent, 'write_log'):
            result = await agent._call_model([], llm.profile_for("qwen38h"), None)
        self.assertEqual(result.text, "Hazır.")
        self.assertFalse(profiles[1].template_kwargs["enable_thinking"])

    def test_stream_stops_repeated_thought_text_and_tool_arguments(self):
        from unittest.mock import MagicMock

        phrase = "intimate atmosphere soft focus background " * 8
        for channel in ("reasoning_content", "content", "tool_calls"):
            with self.subTest(channel=channel):
                events = []
                for start in range(0, len(phrase), 9):
                    chunk = phrase[start:start + 9]
                    delta = ({"tool_calls": [{"index": 0, "function": {"arguments": chunk}}]}
                             if channel == "tool_calls" else {channel: chunk})
                    events.append(("data: " + json.dumps({"choices": [{"delta": delta}]})).encode())
                response = MagicMock()
                response.__enter__.return_value = events
                with patch.object(llm.urllib.request, "urlopen", return_value=response):
                    reply = llm.stream_chat(MagicMock(port=8080), [], llm.profile_for("qwen38h"))
                self.assertTrue(reply.looped)
                self.assertEqual(reply.text, "")
                self.assertEqual(reply.tool_calls, [])

    async def test_empty_retry_disables_thinking(self):
        profiles = []

        def invoke(fn, _unused):
            return fn(None)

        def stream(_client, _messages, profile, _tools, _choice):
            profiles.append(profile)
            if len(profiles) == 1:
                return llm.Reply(finish_reason="length")
            return llm.Reply(text="Hazır.")

        with patch.object(agent, "with_translator", side_effect=invoke), patch.object(
            agent, "_stream", side_effect=stream
        ), patch.object(agent, "_check_stop"), patch.object(agent, 'write_log'):
            result = await agent._call_model([], llm.profile_for("qwen38h"), None)
        self.assertEqual(result.text, "Hazır.")
        self.assertTrue(profiles[0].template_kwargs["enable_thinking"])
        self.assertFalse(profiles[1].template_kwargs["enable_thinking"])
        self.assertEqual(profiles[0].max_reply_tokens, profiles[1].max_reply_tokens)

    async def test_queued_draft_cannot_be_revised_or_queued_again(self):
        turn = {"tools_ok": set(), "steps": [], "notes": [], "drafts": {}, "images": []}
        messages = []
        reply = llm.Reply(tool_calls=[
            call("queue_image", draft_id="D1"),
            call("save_image_prompt", revises="D1"),
            call("queue_image", draft_id="D1"),
            call("queue_image", draft_id="D2"),
        ])
        run = AsyncMock(return_value=("Queued draft", None))
        with patch.object(agent.tools, "run", run), patch.object(agent, "_check_stop"):
            await agent._run_tool_calls(reply, messages, turn)
        self.assertEqual(run.await_count, 2)
        self.assertEqual(turn["queued_ids"], {"D1", "D2"})
        self.assertTrue(turn["notes"][1].startswith("Error"))
        self.assertTrue(turn["notes"][2].startswith("Error"))

    def test_request_asks_for_usage(self):
        body = json.loads(llm._request_body([], llm.profile_for("qwen38h"), None))
        self.assertTrue(body["stream_options"]["include_usage"])
        self.assertTrue(body["chat_template_kwargs"]["enable_thinking"])
        self.assertEqual(body["dry_multiplier"], 0.8)

    def test_stream_collects_usage_without_choices(self):
        from unittest.mock import MagicMock

        events = [
            {"choices": [{"delta": {"reasoning_content": "abc"}}]},
            {"choices": [{"delta": {"content": "Ready"}, "finish_reason": "stop"}]},
            {"choices": [], "usage": {"prompt_tokens": 10, "completion_tokens": 5}},
        ]
        response = MagicMock()
        response.__enter__.return_value = [
            ("data: " + json.dumps(event)).encode() for event in events
        ]
        client = MagicMock(port=8080)
        with patch.object(llm.urllib.request, "urlopen", return_value=response):
            reply = llm.stream_chat(client, [], llm.profile_for("qwen38h"))
        self.assertEqual(reply.reasoning_chars, 3)
        self.assertEqual(reply.usage["completion_tokens"], 5)
        self.assertEqual(reply.text, "Ready")

    def test_only_initial_round_has_thinking(self):
        profile = llm.profile_for("qwen38h")
        self.assertIs(agent._round_profile(profile, False), profile)
        for _ in range(agent.MAX_ROUNDS):
            continuation = agent._round_profile(profile, True)
            self.assertFalse(continuation.template_kwargs["enable_thinking"])
            self.assertEqual(continuation.max_reply_tokens, profile.max_reply_tokens)
        self.assertTrue(profile.template_kwargs["enable_thinking"])


SAMPLE_SCENE = (
    "A quiet SCENE at dusk seen from a low camera near the entrance. "
    "A narrow path leads toward a weathered stone arch in the middle distance. "
    "The foreground frames the composition with soft dark silhouettes. "
    "Warm light spills across the textured ground from the left. "
    "A pale blue sky contrasts with the amber highlights on the surfaces. "
    "Small details along the edges establish depth without distracting from the subject. "
    "The camera holds a wide, balanced composition with crisp central detail. "
    "Soft shadows gradually deepen toward the far background. "
    "Subtle reflections give the scene a natural photographic finish."
)


class ConversationReliabilityTests(unittest.IsolatedAsyncioTestCase):
    async def test_saved_scene_shows_short_summary(self):
        run = AsyncMock(return_value=("Saved draft D1", {"id": "D1", "version": 1}))
        response = llm.Reply(tool_calls=[call("save_image_prompt", prompt=SAMPLE_SCENE.replace("SCENE", "garden"),
                                              aspect="2:3", after_save="draft", complete_request=True,
                                              title="Gün Batımında Bahçe",
                                              summary="Gün batımında bir bahçe.")])
        message, model, _ = await self.converse("Bahçe görseli hazırla", [response, llm.Reply(text="Bahçenin ışığını sevdim.")], run)
        self.assertIn("Bahçenin ışığını sevdim.", message["text"])
        self.assertIsNone(model.await_args.args[2])
        self.assertIn("Gün batımında bir bahçe.", message["text"])
        self.assertIn("### Gün Batımında Bahçe", message["text"])
        self.assertNotIn("**Sahne**", message["text"])
        self.assertNotIn("kuyruğuna iş eklenmedi", message["text"])

    async def converse(self, text, replies, run, images=(), history=()):
        model = AsyncMock(side_effect=replies)
        request = {"text": text, "images": list(images), "history": list(history)}
        with patch.object(agent.runtime_state, "cevirici", SimpleNamespace(llm="qwen38h")), \
                patch.object(agent.store, "load", return_value={"drafts": {}}), \
                patch.object(agent.memory, "load", return_value={"preferences": "", "handoff": ""}), \
                patch.object(agent, "_model_can_see", return_value=True), \
                patch.object(agent.context, "library_thumbnail", return_value=b"image"), \
                patch.object(agent.tools, "run", run), \
                patch.object(agent, "_call_model", model), \
                patch.object(agent, "_check_stop"):
            reply, turn = await agent._converse(request, 1)
        return agent._reply_message(reply, turn), model, turn

    async def test_direct_reference_video_queues_and_confirms_once(self):
        run = AsyncMock(side_effect=[("Saved video draft D1", {"id": "D1", "version": 1}),
                                     ("Queued video draft D1", "Queued")])
        response = llm.Reply(tool_calls=[call("save_video_prompt", start_image="A", after_save="start",
                                              clip_seconds=8, clips=[], complete_request=True)])
        message, model, turn = await self.converse("bu görseli videolaştır", [response, llm.Reply(text="Sahne hazır.")], run, images=["A"])
        self.assertEqual(run.await_count, 2)
        self.assertEqual(run.await_args.args[:2], ("queue_video", {"draft_id": "D1", "start_now": True}))
        self.assertTrue(turn["handoff_comfy"])
        self.assertIn("kuyruğa eklendi", message["text"])
        self.assertNotIn("D1", message["text"])
        self.assertNotIn("GPU", message["text"])
        self.assertEqual(model.await_count, 2)
        first = model.await_args_list[0].args
        self.assertIn("H3 writing guide", first[0][0]["content"])
        self.assertNotIn("Character profiles", first[0][0]["content"])
        self.assertIn("Selected library image A", str(first[0][-1]["content"]))
        self.assertNotIn("save_image_prompt", {t["function"]["name"] for t in first[2]})

    async def test_recovered_reference_error_completes_without_third_inference(self):
        run = AsyncMock(side_effect=[
            ("Error: start_image must be the id of an attached library image.", None),
            ("Saved video draft D1", {"id": "D1", "version": 1}),
            ("Queued video draft D1", "Queued"),
        ])
        first = llm.Reply(tool_calls=[call("save_video_prompt", start_image="misspelled", after_save="start",
                                          complete_request=True)])
        second = llm.Reply(tool_calls=[call("save_video_prompt", after_save="start", complete_request=True)])
        message, model, turn = await self.converse("bu imagedan video elde edelim", [first, second, llm.Reply(text="Sahne hazır.")], run,
                                                  images=["actual"])
        self.assertEqual(model.await_count, 3)
        self.assertIn("Üretim kuyruğa eklendi", message["text"])
        self.assertNotIn("Taslak kaydedilemedi", message["text"])
        self.assertTrue(turn["handoff_comfy"])

    async def test_prompt_only_never_queues_even_if_model_claims_success(self):
        run = AsyncMock(return_value=("Saved video draft D1", {"id": "D1", "version": 1}))
        response = llm.Reply(tool_calls=[call("save_video_prompt", after_save="draft", start_image="A")])
        message, _, turn = await self.converse("video promptu yaz", [response, llm.Reply(text="GPU çalışıyor, bitti!")], run)
        run.assert_awaited_once()
        self.assertFalse(turn["handoff_comfy"])
        self.assertIn("Taslak kaydedildi", message["text"])
        self.assertNotIn("kuyruğa", message["text"])
        self.assertNotIn("bitti", message["text"])

    async def test_failed_queue_preserves_save_and_never_claims_success(self):
        run = AsyncMock(side_effect=[("Saved video draft D1", {"id": "D1", "version": 1}),
                                     ("Error: queue unavailable", None)])
        response = llm.Reply(tool_calls=[call("save_video_prompt", after_save="start", start_image="A")])
        retry = llm.Reply(tool_calls=[call("queue_video", draft_id="D1", start_now=True)])
        message, model, turn = await self.converse("videolaştır", [response, retry, llm.Reply(text="Sırada!")], run)
        self.assertEqual(run.await_count, 2)
        self.assertIn("Kuyruk işlemi doğrulanamadı", message["text"])
        self.assertIn("queue unavailable", message["text"])
        self.assertFalse(turn["handoff_comfy"])
        self.assertTrue(model.await_args_list[1].args[1].template_kwargs["enable_thinking"])

    async def test_normal_chat_excludes_production_guides(self):
        run = AsyncMock()
        message, model, _ = await self.converse("naber bebek", [llm.Reply(text="Selam!")], run)
        run.assert_not_awaited()
        self.assertEqual(message["text"], "Selam!")
        prompt = model.await_args.args[0][0]["content"]
        self.assertNotIn("H3 writing guide", prompt)
        self.assertNotIn("Character profiles", prompt)
        self.assertFalse(model.await_args.args[1].template_kwargs["enable_thinking"])
        self.assertEqual({t["function"]["name"] for t in model.await_args.args[2]}, {"update_memory"})

    async def test_video_invitation_is_conversation_not_production(self):
        run = AsyncMock()
        message, model, _ = await self.converse("video yapalim mi seninle ne dersin?", [llm.Reply(text="Hazırım!")], run)
        run.assert_not_awaited()
        messages, profile, tool_defs, _ = model.await_args.args
        self.assertFalse(profile.template_kwargs["enable_thinking"])
        self.assertNotIn("H3 writing guide", messages[0]["content"])
        self.assertEqual({t["function"]["name"] for t in tool_defs}, {"update_memory"})
        self.assertEqual(message["text"], "Hazırım!")

    async def test_reference_followup_inherits_video_guide(self):
        run = AsyncMock(side_effect=[("Saved video draft D1", {"id": "D1", "version": 1}),
                                     ("Queued video draft D1", "Queued")])
        response = llm.Reply(tool_calls=[call("save_video_prompt", start_image="A", after_save="start",
                                             complete_request=True)])
        history = [{"id": "1", "role": "user", "text": "video yapalim mi seninle ne dersin?"},
                   {"id": "2", "role": "assistant", "text": "Hazırım, görseli gönder."}]
        _, model, turn = await self.converse("burada öfkeli şekilde ayağa kalk ve staffı yere vur",
                                               [response, llm.Reply(text="Sahne hazır.")], run, images=["A"], history=history)
        messages, profile, tool_defs, _ = model.await_args_list[0].args
        self.assertEqual(turn["guides"], {"video"})
        self.assertIn("H3 writing guide", messages[0]["content"])
        self.assertFalse(profile.template_kwargs["enable_thinking"])
        names = {t["function"]["name"] for t in tool_defs}
        self.assertIn("save_video_prompt", names)
        self.assertNotIn("save_image_prompt", names)
        self.assertNotIn("web_search", names)
        self.assertNotIn("start_batch", names)
        self.assertEqual(run.await_count, 2)

    def test_uncertain_and_compound_work_keeps_full_capabilities(self):
        for text in ("on farklı görsel üret", "video için araştırma yap", "bunu halleder misin",
                     "video ne durumda sonra yeniden üret"):
            with self.subTest(text=text):
                route, _ = agent._context_route(text, {}, [])
                self.assertEqual(route, "full")
        route, guides = agent._context_route("son video ne durumda", {}, [])
        self.assertEqual((route, guides), ("status", set()))

    def test_route_reasoning_can_recover_without_mutating_profile(self):
        profile = llm.profile_for("qwen38h")
        fast = agent._round_profile(profile, False, initial_thinking=False)
        recovery = agent._round_profile(profile, True, initial_thinking=False, needs_reasoning=True)
        self.assertFalse(fast.template_kwargs["enable_thinking"])
        self.assertTrue(recovery.template_kwargs["enable_thinking"])
        self.assertTrue(profile.template_kwargs["enable_thinking"])
        self.assertEqual(fast.max_reply_tokens, profile.max_reply_tokens)

    async def test_multiple_requested_steps_are_not_truncated(self):
        run = AsyncMock(side_effect=[("Saved draft D1", {"id": "D1", "version": 1}),
                                     ("Queued draft D1", "Queued"),
                                     ("Saved draft D2", {"id": "D2", "version": 1}),
                                     ("Queued draft D2", "Queued")])
        first = llm.Reply(tool_calls=[call("save_image_prompt", prompt=SAMPLE_SCENE.replace("SCENE", "garden"), after_save="queue")])
        second = llm.Reply(tool_calls=[call("save_image_prompt", prompt=SAMPLE_SCENE.replace("SCENE", "room"), after_save="queue", complete_request=True)])
        message, model, turn = await self.converse("iki görseli kuyruğa ekle", [first, second, llm.Reply(text="Sahneler hazır.")], run)
        self.assertEqual(model.await_count, 3)
        self.assertEqual(turn["queued_ids"], {"D1", "D2"})
        self.assertNotIn("D2", message["text"])
        self.assertEqual(message["text"].count("Üretim kuyruğa eklendi"), 2)
        self.assertFalse(turn["handoff_comfy"])

    async def test_combined_and_explicit_queue_cannot_duplicate(self):
        run = AsyncMock(side_effect=[("Saved video draft D1", {"id": "D1", "version": 1}),
                                     ("Queued video draft D1", "Queued")])
        response = llm.Reply(tool_calls=[call("save_video_prompt", after_save="queue", start_image="A"),
                                         call("queue_video", draft_id="D1")])
        message, _, turn = await self.converse("video kuyruğa ekle", [response, llm.Reply(text="Kuyrukta")], run)
        self.assertEqual(run.await_count, 2)
        self.assertEqual(turn["queued_ids"], {"D1"})
        self.assertFalse(turn["handoff_comfy"])
        self.assertIn("kuyruğa eklendi", message["text"])

    def test_history_budget_preserves_reference_id(self):
        history = [{"role": "user", "text": "old reference", "images": ["A"]}]
        for _ in range(20):
            history += [{"role": "user", "text": "old topic " * 100},
                        {"role": "assistant", "text": "old answer " * 100}]
        messages = agent.context.build_messages("system", history, "video", llm.profile_for("qwen38h"))
        self.assertLess(agent.context.messages_tokens(messages), 3600)
        self.assertIn("Selected library image A", messages[0]["content"])

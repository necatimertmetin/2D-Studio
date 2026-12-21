import unittest
from unittest.mock import patch

from twod import image, tools
from twod import agent
from twod.prompts import read_prompt


class ImageSchemaSlimTests(unittest.TestCase):
    def test_guides_are_conditional(self):
        self.assertFalse(agent._needs_special_guide("Draw a landscape"))
        self.assertTrue(agent._needs_special_guide("NSFW image"))
        self.assertTrue(agent._needs_special_guide("revise this", [{"role": "user", "text": "NSFW image"}]))
        self.assertFalse(agent._needs_identity("Draw a landscape"))
        self.assertTrue(agent._needs_identity("Kendini çiz"))

    def test_chat_can_omit_visual_identity(self):
        with_identity = read_prompt("chat")
        without_identity = read_prompt("chat", include_identity=False)
        self.assertLess(len(without_identity), len(with_identity))

    def test_video_guide_can_omit_special_instructions(self):
        with patch.object(agent, "read_prompt", side_effect=lambda name, **kw: {
            "video": "Base {{ADULT_GUIDE}}", "video_adult": "Special guide"
        }[name]) as read:
            normal = agent._video_guide(standalone=False, include_special=False)
            self.assertNotIn("Special guide", normal)
            self.assertNotIn("{{ADULT_GUIDE}}", normal)
            self.assertEqual(read.call_count, 1)
            special = agent._video_guide(standalone=False, include_special=True)
            self.assertIn("Special guide", special)

    def test_catalog_search_returns_only_matching_details(self):
        people = {"hero": {"karakter": {"ad": "Hero", "gorunum": "silver hair"}, "tetik": "hero"}}
        with patch.object(image, 'chat_character_loras', return_value=people), \
             patch.object(image, 'chat_extra_loras', return_value={"style": {"not": "warm"}}):
            import json
            result, _ = image.find_image_loras({"query": "Hero"})
        self.assertEqual(json.loads(result)[0]["id"], "hero")
        self.assertEqual(len(json.loads(result)), 1)

    def test_save_schema_uses_presets_and_has_no_lora_fields(self):
        schema = image.definitions()[0]["function"]["parameters"]
        self.assertTrue({"prompt", "after_save", "title", "summary"} <= set(schema["required"]))
        self.assertTrue({"aspect", "person_lora", "extra_loras", "regional"}.isdisjoint(schema["properties"]))

    def test_save_uses_preset_without_aspect(self):
        with patch.object(image, "read_presets", return_value={"image_ratio": "3:4"}), \
             patch.object(image.store, "save_draft", return_value={"id": "D1", "version": 1}) as save:
            image.save_image_prompt({"prompt": "A blue cup", "title": "Cup"}, 0)
        self.assertEqual(save.call_args.args[0]["aspect"], "3:4")

    def test_lora_configuration_is_consumed_once(self):
        turn = {"epoch": 0}
        with patch.object(image, 'chat_character_loras', return_value={"hero": {}}), \
             patch.object(image, 'chat_extra_loras', return_value={}):
            result, _ = image.configure_image_loras({"person_lora": "hero"}, turn)
        self.assertFalse(result.startswith("Error"))
        with patch.object(image, "save_image_prompt", return_value=("Saved", {"id": "D1"})) as save:
            operation = tools.run("save_image_prompt", {"prompt": "Scene"}, turn)
            with self.assertRaises(StopIteration):
                operation.send(None)
        self.assertEqual(save.call_args.args[0]["person_lora"], "hero")
        self.assertNotIn("next_image_loras", turn)

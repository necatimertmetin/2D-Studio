import unittest

from twod import context, memory, tool_groups, tools
import json


class ToolGroupsTests(unittest.TestCase):
    def test_every_tool_is_discoverable(self):
        definitions = tools.definitions() + [memory.TOOL]
        names = {d["function"]["name"] for d in definitions}
        grouped = set().union(*tool_groups.GROUPS.values()) | {"update_memory"}
        self.assertEqual(names - grouped, set())

    def test_only_selected_groups_are_exposed(self):
        definitions = tools.definitions() + [memory.TOOL]
        initial = tool_groups.filter_definitions(definitions, set())
        self.assertEqual({d["function"]["name"] for d in initial}, {"update_memory", "select_tool_groups"})
        turn = {"tool_groups": set(), "guides": set()}
        tool_groups.select({"groups": ["image", "web"]}, turn)
        opened = tool_groups.filter_definitions(definitions, turn["tool_groups"])
        names = {d["function"]["name"] for d in opened}
        self.assertIn("save_image_prompt", names)
        self.assertIn("web_search", names)
        self.assertNotIn("save_video_prompt", names)
        self.assertEqual(turn["guides"], {"image"})
        self.assertLess(context.estimate_tokens(json.dumps(initial)), context.estimate_tokens(json.dumps(definitions)))

    def test_invalid_selection_does_not_change_state(self):
        turn = {"tool_groups": {"image"}}
        result, _ = tool_groups.select({"groups": ["invalid"]}, turn)
        self.assertTrue(result.startswith("Error"))
        self.assertEqual(turn["tool_groups"], {"image"})

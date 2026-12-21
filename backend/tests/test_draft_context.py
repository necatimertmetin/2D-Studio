import json
import unittest
from unittest.mock import patch

from twod import agent, tools


class DraftContextTests(unittest.TestCase):
    def test_system_has_no_automatic_draft_dump(self):
        self.assertNotIn("Drafts in this chat", agent._system_text())
        self.assertFalse(hasattr(agent, "_drafts_text"))

    def test_read_draft_returns_only_requested_draft(self):
        data = {"archived_drafts": {}, "drafts": {
            "D1": {"id": "D1", "version": 1, "kind": "image", "prompt": "First", "updated": 1},
            "D2": {"id": "D2", "version": 1, "kind": "image", "prompt": "Second", "updated": 2},
        }}
        with patch.object(tools.store, "load", return_value=data):
            operation = tools.run("read_draft", {"draft_id": "D1"}, {"epoch": 0})
            with self.assertRaises(StopIteration) as result:
                operation.send(None)
        body, _ = result.exception.value
        self.assertEqual(json.loads(body)["prompt"], "First")
        self.assertNotIn("Second", body)

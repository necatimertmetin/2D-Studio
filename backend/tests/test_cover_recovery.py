import unittest
from unittest.mock import patch

from twod import agent, audio


class CoverRecoveryTests(unittest.TestCase):
    def test_recover_selected_cover_only(self):
        request = "Beğendiğim şu müzik için kare albüm kapağı tasarla ve üretime gönder. Galeri yolu: audio/studio_music/song.mp3"
        track = agent.cover_track(request)
        raw = '<tool_call><function=save_image_prompt><parameter="title">Night</parameter><parameter="prompt">Square artwork</parameter></function></tool_call>'
        reply = agent.recover_cover_call(raw, track)
        args = agent._parse_arguments(reply.tool_calls[0])
        self.assertEqual(args["album_track"], "audio/studio_music/song.mp3")
        self.assertEqual(args["after_save"], "queue")
        self.assertIsNone(agent.recover_cover_call(raw, None))

    def test_reject_other_functions_and_extra_content(self):
        self.assertIsNone(agent.recover_cover_call("<tool_call><function=queue_image></function></tool_call>", "audio/a.mp3"))
        self.assertIsNone(agent.cover_track("Bütün şarkılara kapak oluştur"))

    def test_selected_track_is_not_hidden_by_liked_list_limit(self):
        rows = [{"path": f"audio/{i}.mp3", "kind": "muzik", "score": 1} for i in range(60)]
        rows[-1]["lyrics"] = "Selected lyrics"
        with patch("server.audio_gallery.audio_items", return_value=rows):
            selected = audio.liked_music("audio/59.mp3")
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0]["lyrics"], "Selected lyrics")


if __name__ == "__main__":
    unittest.main()

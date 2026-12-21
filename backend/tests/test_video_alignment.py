import unittest
from unittest.mock import patch

from twod import video


class VideoAlignmentTests(unittest.TestCase):
    def test_start_only_keeps_i2va_alignment(self):
        clip = {"action": "[Shot 1] A woman opens a door.", "soundscape": "A creak."}
        prompt = video.build_clip_prompt(clip)
        self.assertTrue(prompt.startswith(video.ALIGNMENT))
        self.assertIn("integrated_multimodal_description: [Shot 1] A woman", prompt)

    def test_end_frame_anchors_last_shot_of_last_clip(self):
        clip = {"action": "[Shot 1] She turns. [Shot 2] She stops.", "soundscape": "Footsteps."}
        with patch.object(video, "_library_entry", return_value={"id": "image"}), \
             patch.object(video.store, "save_draft", return_value={"id": "D1", "version": 1}) as save:
            video.save_video_prompt({"start_image": "a", "end_image": "b",
                                     "clip_seconds": 5, "clips": [clip, clip]}, 1)
        prompts = save.call_args.args[0]["clips"]
        self.assertTrue(prompts[0].startswith(video.ALIGNMENT))
        self.assertIn("Picture 2 (from Shot 2)", prompts[1])
        self.assertIn("5.00-second mark", prompts[1])


if __name__ == "__main__":
    unittest.main()

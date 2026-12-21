import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from generation import engine, h3


class H3FramesTest(unittest.TestCase):
    def test_native_first_to_last(self):
        graph = h3._stage_one("motion", 320, 192, 124, "test", "first.png", last_frame_name="last.png")
        inputs = graph["i2v"]["inputs"]
        self.assertEqual(inputs["first_frame"], ["olc", 0])
        self.assertEqual(inputs["last_frame"], ["son", 0])
        self.assertEqual(graph["son"]["inputs"]["image"], "last.png")
        self.assertEqual(graph["kay"]["inputs"]["positive"], ["i2v", 0])

    def test_reference_and_audio_use_final_guide(self):
        graph = h3._stage_one("motion", 320, 192, 124, "test", "first.png",
                           audio_reference="voice.wav", last_frame_name="last.png")
        self.assertEqual(graph["i2v"]["class_type"], "MiniMaxH3ReferenceToVideo")
        self.assertEqual(graph["son_kilavuz"]["inputs"]["frame_idx"], -1)
        self.assertEqual(graph["son_kilavuz"]["inputs"]["positive"], ["ilk", 0])
        self.assertEqual(graph["kay"]["inputs"]["positive"], ["son_kilavuz", 0])

    def test_continuation_retains_final_anchor(self):
        graph = h3._stage_one("motion", 320, 192, 124, "test", continuation="previous.mp4", last_frame_name="last.png")
        self.assertEqual(graph["son_kilavuz"]["inputs"]["frame_idx"], -1)
        self.assertEqual(graph["kil"]["inputs"]["positive"], ["son_kilavuz", 0])
        self.assertEqual(graph["kil"]["inputs"]["frame_idx"], 0)
        self.assertEqual(graph["kay"]["inputs"]["positive"], ["kil", 0])

    def test_engine_passes_legacy_end_to_last_piece(self):
        class StopGeneration(Exception):
            pass

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "is.json").write_text(json.dumps({"h3_gorseller": [{"rol": "son"}]}))
            (folder / "h3_gorsel_0.png").write_bytes(b"end")
            first = folder / "p01"
            first.mkdir()
            (first / "tamam").touch()
            (first / "00001.png").write_bytes(b"previous")
            with patch.object(engine, 'upload_image_file', return_value="first.png"), patch.object(
                h3, 'generate_segment', side_effect=StopGeneration
            ) as render:
                with self.assertRaises(StopGeneration):
                    engine.generate_pipeline(folder, ["first", "last"], "", [5, 5], starting_frame=b"start", color_match=0,
                                       model="h3", mp=0.5, seed=2**64-1, log=lambda _: None)
                self.assertEqual(render.call_args.kwargs["last_frame"], b"end")
                self.assertEqual(render.call_args.args[1], 2)
                self.assertEqual(render.call_args.args[5], 1)


if __name__ == "__main__":
    unittest.main()

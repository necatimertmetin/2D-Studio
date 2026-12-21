import unittest
from unittest.mock import patch

from media import lineage


class LineageTests(unittest.TestCase):
    @patch("server.audio_gallery.audio_items", return_value=[])
    @patch("media.gallery.gallery_items", return_value=[
        {"referans_id": "external"},
        {"yol": "first.png", "kutuphane_id": "first"},
        {"yol": "second.png"},
        {"yol": "video.mp4"},
    ])
    @patch.object(lineage, 'read_output_metadata')
    def test_sources_and_outputs_use_shared_identity(self, detay, _gallery, _audio):
        metadata = {
            "first.png": {"kaynak_refler": ["external"]},
            "second.png": {"kaynak_refler": ["first", "first"]},
            "video.mp4": {"kaynak": "first.png"},
        }
        detay.side_effect = lambda path: metadata[path.name]
        result = lineage.asset_lineage("cikti/first.png")
        self.assertEqual([x["key"] for x in result["sources"]], ["ref/external"])
        self.assertEqual([x["key"] for x in result["outputs"]], ["cikti/second.png", "cikti/video.mp4"])
        self.assertEqual(lineage.asset_lineage("missing"), {"sources": [], "outputs": []})

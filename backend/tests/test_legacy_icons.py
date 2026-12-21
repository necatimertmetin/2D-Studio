import unittest
from types import SimpleNamespace
from unittest.mock import patch

from aiohttp import web
from server.app import legacy_icon


class LegacyIconsTest(unittest.IsolatedAsyncioTestCase):
    async def test_historical_icon_paths(self):
        for old, current in [
            ("ikon-192.png", "icon-192.png"),
            ("yeni/ikon-1.svg", "icon-1.svg"),
            ("yeni/onizleme.html", "preview.html"),
            ("zincir.ico", "studio.ico"),
        ]:
            with patch("server.app.web.FileResponse") as response:
                await legacy_icon(SimpleNamespace(match_info={"path": old}))
            path = response.call_args.args[0]
            self.assertEqual(path.name, current)
            self.assertTrue(path.is_file())

    async def test_paths_cannot_escape_icon_directory(self):
        with self.assertRaises(web.HTTPNotFound):
            await legacy_icon(SimpleNamespace(match_info={"path": "../../index.html"}))

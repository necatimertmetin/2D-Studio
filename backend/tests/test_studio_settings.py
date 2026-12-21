import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from aiohttp import web

from server.studio_settings import check_running_llm, require_local, validate_settings


class LocalSettingsTests(unittest.TestCase):
    def request(self, remote="127.0.0.1", host="localhost", headers=None):
        return SimpleNamespace(remote=remote, host=host, scheme="http", headers=headers or {})

    def test_local_same_origin(self):
        require_local(self.request(headers={"Origin": "http://localhost"}))

    def test_rejects_remote_forwarded_and_cross_origin(self):
        for req in (self.request(remote="192.168.1.2"), self.request(host="evil.example"),
                    self.request(headers={"X-Forwarded-For": "127.0.0.1"}),
                    self.request(headers={"Origin": "https://evil.example"})):
            with self.subTest(req=req), self.assertRaises(web.HTTPForbidden):
                require_local(req)

    def test_validate_checks_required_paths_without_saving(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaises(ValueError):
                validate_settings({"comfyui": {"root": str(root)}})
            (root / "main.py").touch()
            with self.assertRaises(ValueError):
                validate_settings({"comfyui": {"root": str(root), "python": str(root / "missing")}})
            python = root / "python"
            python.touch()
            config = validate_settings({"comfyui": {"root": str(root), "python": str(python)}})
            self.assertEqual(config["comfyui"]["python"], str(python))
            self.assertEqual({p.name for p in root.iterdir()}, {"main.py", "python"})

    def test_llm_check_never_starts_a_session(self):
        with patch("core.state.cevirici", None), patch("server.studio_settings.urllib.request.urlopen") as request:
            self.assertIsNone(check_running_llm())
            request.assert_not_called()
        with patch("core.state.cevirici", SimpleNamespace(port=12345)), patch("server.studio_settings.urllib.request.urlopen") as request:
            request.return_value.__enter__.return_value.status = 200
            self.assertTrue(check_running_llm()["ok"])
            request.assert_called_once_with("http://127.0.0.1:12345/health", timeout=2)

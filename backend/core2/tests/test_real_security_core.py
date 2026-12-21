"""Integration tests for the *real* aiohttp security middleware and Core ASGI bridge.

Only the heavyweight generation.engine import is substituted, so these tests
exercise security.koruma_kur itself (not a hand-written test auth middleware).
No GPU, model, subprocess, machine power operation or network listener is used.
"""
import base64
import importlib.util
import ipaddress
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

BACKEND = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND))

from server.core_system import (  # noqa: E402
    HEALTH_PATH,
    OVERVIEW_PATH,
    POWER_READINESS_PATH,
    register_core_system_overview,
)


def load_real_security(temp_root):
    """Load the genuine security.py with only its GPU engine dependency stubbed."""
    engine = types.ModuleType("generation.engine")
    engine.KOK = temp_root
    generation = types.ModuleType("generation")
    generation.__path__ = []
    generation.engine = engine
    spec = importlib.util.spec_from_file_location(
        "studio_security_under_test", BACKEND / "server" / "security.py"
    )
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"generation": generation, "generation.engine": engine}):
        spec.loader.exec_module(module)
    module.SADECE_EV = False
    return module


class RealSecurityIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import tempfile

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        (root / "user").mkdir()
        (root / "user" / "zincir_parola.txt").write_text(
            "test-password", encoding="utf-8"
        )
        self.security = load_real_security(root)
        self.calls = []

        async def snapshot():
            self.calls.append("snapshot")
            return {
                "calisiyor": True,
                "sira": [{"id": "private-id", "prompt": "do not expose"}],
                "comfy_erisilebilir": True,
                "comfy_mesgul": False,
                "bekci": {},
                "lora_egitim": False,
            }

        app = web.Application()
        self.security.install_access_guard(app)
        with patch.dict("os.environ", {"STUDIO_CORE_SYSTEM_OVERVIEW": "1"}):
            self.assertTrue(register_core_system_overview(app, status_provider=snapshot))
        self.client = TestClient(TestServer(app))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()

    async def test_loopback_direct_access_keeps_existing_behavior(self):
        async with self.client.get(OVERVIEW_PATH) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual((await response.json())["queued_jobs"], 1)
        self.assertEqual(self.calls, ["snapshot"])

    async def test_private_lan_requires_basic_auth_in_default_mode(self):
        auth = "Basic " + base64.b64encode(b"zincir:test-password").decode()
        with (
            patch.object(
                self.security, "_ip", return_value=ipaddress.ip_address("192.168.1.24")
            ),
            patch.object(self.security, "_direct", return_value=True),
        ):
            async with self.client.get(OVERVIEW_PATH) as response:
                self.assertEqual(response.status, 401)
                self.assertIn("Basic", response.headers["WWW-Authenticate"])
            async with self.client.get(OVERVIEW_PATH, headers={"Authorization": auth}) as response:
                self.assertEqual(response.status, 200)
                body = await response.json()
                self.assertNotIn("prompt", str(body))
        self.assertEqual(self.calls, ["snapshot"])

    async def test_public_connection_requires_password_and_allows_api(self):
        auth = "Basic " + base64.b64encode(b"zincir:test-password").decode()
        with (
            patch.object(
                self.security, "_ip", return_value=ipaddress.ip_address("203.0.113.9")
            ),
            patch.object(self.security, "_direct", return_value=False),
        ):
            for path in (HEALTH_PATH, OVERVIEW_PATH, POWER_READINESS_PATH):
                async with self.client.get(path, headers={"Authorization": auth}) as response:
                    self.assertEqual(response.status, 200)
                async with self.client.get(path) as response:
                    self.assertEqual(response.status, 401)
        self.assertEqual(self.calls, ["snapshot", "snapshot"])

    async def test_local_mode_denies_external_requests(self):
        auth = "Basic " + base64.b64encode(b"zincir:test-password").decode()
        with (patch.object(self.security, "SADECE_EV", True),
              patch.object(self.security, "_direct", return_value=False)):
            async with self.client.get(OVERVIEW_PATH, headers={"Authorization": auth}) as response:
                self.assertEqual(response.status, 403)
        self.assertEqual(self.calls, [])

    async def test_forwarded_header_is_never_trusted_for_direct_loopback(self):
        async with self.client.get(
            OVERVIEW_PATH, headers={"X-Forwarded-For": "127.0.0.1"}
        ) as response:
            self.assertEqual(response.status, 401)
        self.assertEqual(self.calls, [])

    async def test_asgi_routes_keep_method_restrictions(self):
        async with self.client.post(OVERVIEW_PATH) as response:
            self.assertEqual(response.status, 405)
        async with self.client.get(HEALTH_PATH) as response:
            self.assertEqual(response.status, 200)
        async with self.client.post(POWER_READINESS_PATH) as response:
            self.assertEqual(response.status, 405)
        self.assertEqual(self.calls, [])

    async def test_no_unexpected_core_api_exposure(self):
        async with self.client.get("/api/v1/nonexistent-system-action") as response:
            self.assertEqual(response.status, 404)
        self.assertEqual(self.calls, [])

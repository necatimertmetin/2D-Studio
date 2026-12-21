"""Core overview uses the existing protected aiohttp process and async state provider."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from server.core_system import (  # noqa: E402
    HEALTH_PATH,
    OVERVIEW_PATH,
    POWER_READINESS_PATH,
    register_core_system_overview,
)


class SystemOverviewIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_opt_in_required(self):
        async def provider():
            return {"sira": []}

        app = web.Application()
        with patch.dict("os.environ", {"STUDIO_CORE_SYSTEM_OVERVIEW": ""}):
            self.assertFalse(register_core_system_overview(app, status_provider=provider))
        protected = {OVERVIEW_PATH, HEALTH_PATH, POWER_READINESS_PATH}
        self.assertFalse(any(r.resource.canonical in protected for r in app.router.routes()))

    async def test_live_data_uses_one_provider_and_existing_middleware(self):
        calls = []

        @web.middleware
        async def access_guard(request, handler):
            if request.headers.get("X-Test-Auth") != "allowed":
                return web.Response(status=403)
            return await handler(request)

        async def provider():
            calls.append("snapshot")
            return {
                "calisiyor": True,
                "comfy_erisilebilir": True,
                "comfy_mesgul": False,
                "sira": [{"id": "private-id", "prompt": "secret prompt"}],
                "bekci": {"terminal": "private details"},
                "lora_egitim": True,
                "log": ["C:/private/path"],
            }

        app = web.Application(middlewares=[access_guard])
        with patch.dict("os.environ", {"STUDIO_CORE_SYSTEM_OVERVIEW": "1"}):
            self.assertTrue(register_core_system_overview(app, status_provider=provider))
        client = TestClient(TestServer(app))
        await client.start_server()
        try:
            async with client.get(OVERVIEW_PATH) as response:
                self.assertEqual(response.status, 403)
            async with client.get(HEALTH_PATH) as response:
                self.assertEqual(response.status, 403)
            self.assertEqual(calls, [])

            async with client.get(HEALTH_PATH, headers={"X-Test-Auth": "allowed"}) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(await response.json(), {
                    "status": "ok", "service": "2d-studio-core"
                })
            self.assertEqual(calls, [])  # FastAPI health never touches GPU or legacy state.

            async with client.get(
                OVERVIEW_PATH, headers={"X-Test-Auth": "allowed"}
            ) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                data = await response.json()
            self.assertEqual(calls, ["snapshot"])
            self.assertEqual(
                data,
                {
                    "running": True,
                    "comfy_available": True,
                    "comfy_busy": False,
                    "queued_jobs": 1,
                    "watchdog_available": True,
                    "training_active": True,
                },
            )
            self.assertNotIn("private", str(data))
            self.assertNotIn("secret", str(data))
            async with client.get(
                POWER_READINESS_PATH, headers={"X-Test-Auth": "allowed"}
            ) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual((await response.json())["requires_force"], True)
            for path in (OVERVIEW_PATH, HEALTH_PATH, POWER_READINESS_PATH):
                async with client.post(path, headers={"X-Test-Auth": "allowed"}) as response:
                    self.assertEqual(response.status, 405)
        finally:
            await client.close()

    async def test_invalid_snapshot_returns_safe_error(self):
        async def provider():
            return {"sira": "invalid private state"}

        app = web.Application()
        with patch.dict("os.environ", {"STUDIO_CORE_SYSTEM_OVERVIEW": "1"}):
            register_core_system_overview(app, status_provider=provider)
        client = TestClient(TestServer(app))
        await client.start_server()
        try:
            async with client.get(OVERVIEW_PATH) as response:
                self.assertEqual(response.status, 502)
                self.assertEqual(
                    await response.json(),
                    {"error": {"code": "invalid_status", "message": "Invalid system status data"}},
                )
        finally:
            await client.close()

    async def test_unexpected_error_is_redacted(self):
        async def provider():
            raise RuntimeError("secret local filesystem path")

        app = web.Application()
        with patch.dict("os.environ", {"STUDIO_CORE_SYSTEM_OVERVIEW": "1"}):
            register_core_system_overview(app, status_provider=provider)
        client = TestClient(TestServer(app))
        await client.start_server()
        try:
            async with client.get(OVERVIEW_PATH) as response:
                self.assertEqual(response.status, 500)
                text = await response.text()
                self.assertIn("internal_error", text)
                self.assertNotIn("secret", text)
        finally:
            await client.close()


    async def test_core_app_is_not_mounted_as_a_wildcard(self):
        async def provider():
            return {"sira": []}

        app = web.Application()
        with patch.dict("os.environ", {"STUDIO_CORE_SYSTEM_OVERVIEW": "1"}):
            self.assertTrue(register_core_system_overview(app, status_provider=provider))
        client = TestClient(TestServer(app))
        await client.start_server()
        try:
            for path in ("/api/v1/openapi.json", "/api/v1/not-allowed"):
                async with client.get(path) as response:
                    self.assertEqual(response.status, 404)
        finally:
            await client.close()

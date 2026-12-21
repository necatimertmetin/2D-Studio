"""Core command bridge authorization and origin parity without running machine commands."""
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from fastapi.testclient import TestClient as FastAPITestClient

from studio_core.app import create_app

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import server  # noqa: E402
from server.core_system import (  # noqa: E402
    COMMAND_PATHS,
    register_core_system_overview,
)

PREPARE = "/api/v1/system/commands/power/prepare"
RESTART = "/api/v1/system/commands/power/restart"
SHUTDOWN = "/api/v1/system/commands/all/shutdown"
COMFY = "/api/v1/system/commands/comfy/stop"


class CoreCommandsIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls = []
        fake = types.ModuleType("server.system")

        async def prepare(request):
            self.calls.append(("prepare", request.remote))
            return web.json_response({
                "jeton": "secret-once", "tut_sn": 3.0, "mesgul": [], "geri_sn": 20,
            })

        async def restart(request):
            payload = await request.json()
            self.calls.append(("restart", payload, request.remote))
            if payload.get("jeton") != "secret-once":
                return web.json_response({"hata": "wrong token"}, status=409)
            return web.json_response({"ok": True, "geri_sn": 20})

        async def shutdown(request):
            self.calls.append(("shutdown", request.remote))
            if request.remote not in ("127.0.0.1", "::1"):
                return web.json_response({"hata": "loopback only"}, status=403)
            return web.json_response({"ok": True})

        async def comfy(request):
            self.calls.append(("comfy", request.remote))
            return web.json_response({"ok": True})

        fake.prepare_pc_restart_request = prepare
        fake.restart_pc_request = restart
        fake.cancel_pc_restart_request = comfy
        fake.restart_comfy_request = comfy
        fake.stop_comfy_request = comfy
        fake.restart_server_request = comfy
        fake.restart_all_request = comfy
        fake.shutdown_request = shutdown
        self.patch_modules = patch.dict(sys.modules, {"server.system": fake})
        self.patch_server = patch.object(server, "system", fake, create=True)
        self.patch_modules.start()
        self.patch_server.start()
        self.addCleanup(self.patch_server.stop)
        self.addCleanup(self.patch_modules.stop)

    async def make_client(self, enabled=True):
        @web.middleware
        async def auth(request, handler):
            if request.headers.get("X-Test-Auth") != "allowed":
                return web.Response(status=403)
            return await handler(request)

        async def status():
            return {"sira": []}

        app = web.Application(middlewares=[auth])
        flags = {
            "STUDIO_CORE_SYSTEM_OVERVIEW": "1",
            "STUDIO_CORE_SYSTEM_WRITES": "1" if enabled else "",
        }
        with patch.dict("os.environ", flags):
            self.assertTrue(register_core_system_overview(app, status_provider=status))
        client = TestClient(TestServer(app))
        await client.start_server()
        self.addAsyncCleanup(client.close)
        return client

    async def test_commands_disabled_by_default(self):
        client = await self.make_client(enabled=False)
        async with client.post(PREPARE, headers={"X-Test-Auth": "allowed"}) as res:
            self.assertEqual(res.status, 404)
        self.assertEqual(self.calls, [])

    async def test_existing_http_auth_denies_before_dispatch(self):
        client = await self.make_client()
        async with client.post(PREPARE) as res:
            self.assertEqual(res.status, 403)
        self.assertEqual(self.calls, [])

    async def test_injected_provider_calls_same_process_legacy_handler(self):
        client = await self.make_client()
        auth = {"X-Test-Auth": "allowed"}
        async with client.post(PREPARE, headers=auth) as res:
            self.assertEqual(res.status, 200)
            self.assertEqual((await res.json())["jeton"], "secret-once")
        async with client.post(
            RESTART, headers=auth, json={"jeton": "secret-once", "zorla": True}
        ) as res:
            self.assertEqual(res.status, 200)
            self.assertEqual(await res.json(), {"ok": True, "geri_sn": 20})
        self.assertEqual(self.calls[0][0], "prepare")
        self.assertEqual(self.calls[1][1], {"jeton": "secret-once", "zorla": True})
        self.assertIn(self.calls[1][2], ("127.0.0.1", "::1"))

    async def test_schema_validation_precedes_legacy_side_effect(self):
        client = await self.make_client()
        for bad in ({}, {"jeton": ""}, {"jeton": "token", "zorla": "yes"}):
            async with client.post(
                RESTART, headers={"X-Test-Auth": "allowed"}, json=bad
            ) as res:
                self.assertEqual(res.status, 422)
                self.assertEqual((await res.json())["error"]["code"], "validation_error")
        self.assertEqual(self.calls, [])

    async def test_error_is_sanitized_and_methods_are_restricted(self):
        client = await self.make_client()
        auth = {"X-Test-Auth": "allowed"}
        async with client.post(RESTART, headers=auth, json={"jeton": "invalid"}) as res:
            self.assertEqual(res.status, 409)
            body = await res.json()
            self.assertEqual(body["error"]["code"], "command_rejected")
            self.assertNotIn("wrong token", str(body))
        async with client.get(COMFY, headers=auth) as res:
            self.assertEqual(res.status, 405)
        self.assertEqual(len(self.calls), 1)

    async def test_shutdown_origin_is_not_synthesized_or_spoofed(self):
        client = await self.make_client()
        async with client.post(
            SHUTDOWN, headers={"X-Test-Auth": "allowed", "X-Forwarded-For": "203.0.113.8"}
        ) as res:
            self.assertEqual(res.status, 200)  # test handler sees physical test loopback
        self.assertIn(self.calls[0][1], ("127.0.0.1", "::1"))

    async def test_no_extra_routes_or_large_payload(self):
        client = await self.make_client()
        auth = {"X-Test-Auth": "allowed"}
        async with client.post(
            COMFY, headers=auth, data=b"x" * 5000
        ) as res:
            self.assertEqual(res.status, 413)
        async with client.post(
            "/api/v1/system/commands/unknown", headers=auth
        ) as res:
            self.assertEqual(res.status, 404)
        self.assertEqual(self.calls, [])


def test_standalone_core_commands_fail_closed():
    with FastAPITestClient(create_app()) as client:
        response = client.post(PREPARE)
        self_restart = client.post(RESTART, json={"jeton": "token"})
    assert response.status_code == 503
    assert self_restart.status_code == 503
    assert response.json()["error"]["code"] == "command_unavailable"
    assert set(COMMAND_PATHS) == {
        "/api/v1/system/commands/power/prepare",
        "/api/v1/system/commands/power/restart",
        "/api/v1/system/commands/power/cancel",
        "/api/v1/system/commands/comfy/restart",
        "/api/v1/system/commands/comfy/stop",
        "/api/v1/system/commands/server/restart",
        "/api/v1/system/commands/all/restart",
        "/api/v1/system/commands/all/shutdown",
    }

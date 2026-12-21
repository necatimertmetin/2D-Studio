"""GPU-free integration checks for the real aiohttp v1 compatibility router."""
import sys
import unittest
from pathlib import Path

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from server.v1_routes import V1_COMPAT_PATHS, register_v1_routes  # noqa: E402


class VersionedReadRoutesTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls = []

        @web.middleware
        async def access_guard(request, handler):
            if request.headers.get("X-Test-Access") != "allowed":
                return web.json_response({"error": "blocked"}, status=403)
            return await handler(request)

        async def legacy_status(request):
            self.calls.append(("status", request.query.get("log")))
            return web.json_response({"status": "running", "log": request.query.get("log")})

        async def legacy_jobs(request):
            self.calls.append(("jobs", None))
            return web.json_response([{"id": "job-1"}])

        app = web.Application(middlewares=[access_guard])
        app.add_routes([
            web.get("/api/durum", legacy_status),
            web.get("/api/isler", legacy_jobs),
        ])
        coverage = register_v1_routes(app)
        self.assertEqual(coverage["registered_operations"], 4)
        app.router.add_get("/{path:.*}", lambda _req: web.Response(text="SPA"))
        self.client = TestClient(TestServer(app))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()

    async def test_status_reuses_legacy_handler_and_query(self):
        headers = {"X-Test-Access": "allowed"}
        async with self.client.get("/api/durum?log=abc", headers=headers) as old:
            old_body = await old.json()
        async with self.client.get("/api/v1/system/status?log=abc", headers=headers) as new:
            assert new.status == 200
            assert await new.json() == old_body
        self.assertEqual(self.calls, [("status", "abc"), ("status", "abc")])

    async def test_jobs_reuses_legacy_handler(self):
        headers = {"X-Test-Access": "allowed"}
        async with self.client.get("/api/isler", headers=headers) as old:
            old_body = await old.json()
        async with self.client.get("/api/v1/jobs", headers=headers) as new:
            assert new.status == 200
            assert await new.json() == old_body
        self.assertEqual(self.calls, [("jobs", None), ("jobs", None)])

    async def test_both_v1_routes_retain_application_middleware(self):
        for route in ("/api/v1/system/status", "/api/v1/jobs"):
            async with self.client.get(route) as response:
                self.assertEqual(response.status, 403)
                self.assertEqual(await response.json(), {"error": "blocked"})
        self.assertEqual(self.calls, [])

    async def test_v1_head_method_matches_existing_get_head_support(self):
        url = "/api/v1/system/status"
        async with self.client.head(url, headers={"X-Test-Access": "allowed"}) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(await response.read(), b"")

    async def test_v1_writes_are_not_exposed(self):
        for route in ("/api/v1/system/status", "/api/v1/jobs"):
            async with self.client.post(route) as response:
                self.assertEqual(response.status, 403)  # middleware before 405
            async with self.client.post(route, headers={"X-Test-Access": "allowed"}) as response:
                self.assertEqual(response.status, 405)


if __name__ == "__main__":
    unittest.main()


class VersionedRouteCoverageTests(unittest.TestCase):
    def test_legacy_module_paths_all_have_explicit_v1_mapping(self):
        """No new API operation should silently escape the English naming policy."""
        import ast

        backend = Path(__file__).resolve().parents[2]
        files = [
            "server/app.py", "media/video_api.py", "lora/training.py",
            "generation/resume.py", "twod/api.py", "twod/tasks.py", "media/trash.py",
        ]
        missing = set()
        checked = 0
        for name in files:
            tree = ast.parse((backend / name).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or not node.args:
                    continue
                func = node.func
                if not isinstance(func, ast.Attribute):
                    continue
                if func.attr not in {"get", "post", "put", "patch", "delete"}:
                    continue
                arg = node.args[0]
                if not isinstance(arg, ast.Constant) or not isinstance(arg.value, str):
                    continue
                path = arg.value
                if path.startswith("/api/") and not path.startswith("/api/v1/"):
                    checked += 1
                    if path not in V1_COMPAT_PATHS:
                        missing.add(path)
        # api/docs is a separate documentation subsystem, not a business domain.
        missing -= {"/api/docs", "/api/docs/routes", "/api/docs/swagger",
                    "/api/docs/theme.css", "/api/docs/swagger-theme.css",
                    "/api/docs/openapi.json"}
        self.assertGreaterEqual(checked, 100)
        self.assertEqual(missing, set())

    def test_all_v1_paths_are_english_and_unique(self):
        self.assertEqual(len(set(V1_COMPAT_PATHS.values())), len(V1_COMPAT_PATHS))
        for old, new in V1_COMPAT_PATHS.items():
            self.assertTrue(old.startswith("/api/"))
            self.assertTrue(new.startswith("/api/v1/"))
            self.assertNotIn("_", new)
            self.assertNotIn("/twod/", new)



class VersionedMutationTests(unittest.IsolatedAsyncioTestCase):
    async def test_mutations_use_original_handler_method_path_params_and_auth(self):
        calls = []

        @web.middleware
        async def auth(request, handler):
            if request.headers.get("X-Test-Access") != "allowed":
                return web.Response(status=403)
            return await handler(request)

        async def mutate(request):
            body = await request.json()
            calls.append((request.match_info["id"], body))
            return web.json_response({"task": request.match_info["id"], **body})

        app = web.Application(middlewares=[auth])
        app.add_routes([web.post("/api/twod/tasks/{id}", mutate)])
        report = register_v1_routes(app)
        self.assertEqual(report["registered_operations"], 1)
        client = TestClient(TestServer(app))
        await client.start_server()
        legacy_url = "/api/twod/tasks/42"
        new_url = "/api/v1/assistant/tasks/42"
        payload = {"action": "cancel"}
        try:
            async with client.post(new_url, json=payload) as denied:
                self.assertEqual(denied.status, 403)
            self.assertEqual(calls, [])
            headers = {"X-Test-Access": "allowed"}
            async with client.post(legacy_url, json=payload, headers=headers) as old:
                old_body = await old.json()
            async with client.post(new_url, json=payload, headers=headers) as new:
                self.assertEqual(new.status, 200)
                self.assertEqual(await new.json(), old_body)
            self.assertEqual(calls, [
                ("42", {"action": "cancel"}),
                ("42", {"action": "cancel"}),
            ])
        finally:
            await client.close()

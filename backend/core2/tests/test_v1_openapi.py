"""Live v1 and legacy OpenAPI catalogues are distinct and read-only."""
import sys
from pathlib import Path

from aiohttp import web

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from server.api_docs import openapi_spec  # noqa: E402


async def handler(_request):
    return web.json_response({"ok": True})


def test_openapi_collections_split_legacy_and_english_v1():
    app = web.Application()
    app.add_routes([
        web.get("/api/durum", handler),
        web.get("/api/v1/system/status", handler),
        web.post("/api/v1/assistant/tasks/{id}", handler),
    ])
    legacy = openapi_spec(app)
    live = openapi_spec(app, v1_only=True)
    assert "/api/durum" in legacy["paths"]
    assert "/api/v1/system/status" not in legacy["paths"]
    assert "/api/durum" not in live["paths"]
    assert "/api/v1/system/status" in live["paths"]
    assert "/api/v1/assistant/tasks/{id}" in live["paths"]
    operation = live["paths"]["/api/v1/assistant/tasks/{id}"]["post"]
    assert operation["parameters"][0]["name"] == "id"
    assert "requestBody" not in operation  # Not yet a typed Core DTO.
    assert live["info"]["version"] == "v1-compat"

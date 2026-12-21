"""Same-origin API catalogue and read-only Swagger for the running aiohttp server."""
from inspect import getdoc
from pathlib import Path
import re

from aiohttp import web


STATIC = Path(__file__).resolve().parents[2] / "frontend" / "static"
SWAGGER = STATIC / "api-swagger.html"
THEME = STATIC.parent / "src" / "theme"
CORE_SCHEMA = STATIC / "core2-openapi.json"
PARAMETER = re.compile(r"{([^}:]+)(?::[^}]+)?}")


async def swagger_page(request):
    return web.FileResponse(SWAGGER, headers={"Cache-Control": "no-cache"})


async def api_swagger_css(request):
    return web.FileResponse(THEME / "apiSwagger.css", headers={"Cache-Control": "no-cache"})


def list_routes(app):
    items = []
    for rota in app.router.routes():
        path = rota.resource.canonical
        if not path.startswith("/api/") or rota.method == "HEAD" or path.endswith(".css"):
            continue
        fonksiyon = rota.handler
        modul = fonksiyon.__module__
        if modul == "__main__":
            modul = "studio_server"
        items.append({
            "method": rota.method,
            "path": path,
            "module": modul,
            "handler": fonksiyon.__name__,
            "description": getdoc(fonksiyon) or "",
        })
    items.sort(key=lambda x: (x["module"], x["path"], x["method"]))
    return items


async def routes_response(req):
    return web.json_response(list_routes(req.app), headers={"Cache-Control": "no-store"})


def openapi_spec(app, *, v1_only=False):
    """Route-only snapshot: do not claim schema/body/response typing for legacy code."""
    paths = {}
    for item in list_routes(app):
        if v1_only and not item["path"].startswith("/api/v1/"):
            continue
        if not v1_only and item["path"].startswith("/api/v1/"):
            continue
        if v1_only and item["path"] in {"/api/v1/docs", "/api/v1/openapi.json", "/api/v1/compat/openapi.json"}:
            continue
        method = item["method"].lower()
        if method not in {"get", "post", "put", "patch", "delete", "options"}:
            continue
        path = PARAMETER.sub(lambda match: "{" + match.group(1) + "}", item["path"])
        parameters = [
            {"name": name, "in": "path", "required": True, "schema": {"type": "string"}}
            for name in PARAMETER.findall(item["path"])
        ]
        operation = {
            "tags": [item["module"]],
            "summary": item["handler"],
            "description": item["description"] or "Legacy endpoint (request and response not typed).",
            "responses": {"default": {"description": "Legacy response; schema not documented."}},
        }
        if parameters:
            operation["parameters"] = parameters
        paths.setdefault(path, {})[method] = operation
    return {
        "openapi": "3.0.3",
        "info": {
            "title": ("2D Studio Live v1 Compatibility API" if v1_only
                      else "2D Studio Legacy API (route inventory)"),
            "version": "v1-compat" if v1_only else "legacy",
            "description": "Auto-discovered aiohttp routes. This is NOT the typed Core 2.0 contract. "
                           "Request bodies and response schemas are intentionally unspecified. "
                           "Interactive submissions are disabled in the Swagger viewer.",
        },
        "paths": paths,
    }


async def compat_schema(req):
    return web.json_response(openapi_spec(req.app, v1_only=True),
                             headers={"Cache-Control": "no-store"})


async def core_schema(request):
    return web.FileResponse(CORE_SCHEMA, headers={"Cache-Control": "no-store"})


async def legacy_schema(req):
    return web.json_response(openapi_spec(req.app), headers={"Cache-Control": "no-store"})


def register_routes(app):
    app.add_routes([
        web.get("/api/v1/docs/routes", routes_response),
        web.get("/api/v1/docs/theme.css", api_swagger_css),
        web.get("/api/v1/legacy/openapi.json", legacy_schema),
        web.get("/api/v1/docs", swagger_page),
        web.get("/api/v1/openapi.json", core_schema),
        web.get("/api/v1/compat/openapi.json", compat_schema),
    ])

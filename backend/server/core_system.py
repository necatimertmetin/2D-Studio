"""Opt-in in-process ASGI bridge for a strict read-only Core System route allowlist.

aiohttp remains the network entrypoint, so its existing LAN/remote authorization
middleware runs before this bridge. The FastAPI app is never exposed as a
separate socket and never shares legacy raw request headers.
"""
import json
import logging
import os
from contextvars import ContextVar

from aiohttp import web

LOGGER = logging.getLogger(__name__)
ENABLE_ENV = "STUDIO_CORE_SYSTEM_OVERVIEW"
OVERVIEW_PATH = "/api/v1/system/overview"
HEALTH_PATH = "/api/v1/system/health"
POWER_READINESS_PATH = "/api/v1/system/power/readiness"
ALLOWED_PATHS = frozenset((OVERVIEW_PATH, HEALTH_PATH, POWER_READINESS_PATH))
WRITE_ENV = "STUDIO_CORE_SYSTEM_WRITES"
COMMAND_PATHS = {
    "/api/v1/system/commands/power/prepare": "power_prepare",
    "/api/v1/system/commands/power/restart": "power_restart",
    "/api/v1/system/commands/power/cancel": "power_cancel",
    "/api/v1/system/commands/comfy/restart": "comfy_restart",
    "/api/v1/system/commands/comfy/stop": "comfy_stop",
    "/api/v1/system/commands/server/restart": "server_restart",
    "/api/v1/system/commands/all/restart": "all_restart",
    "/api/v1/system/commands/all/shutdown": "all_shutdown",
}
_active_request: ContextVar[web.Request | None] = ContextVar("core_system_request", default=None)


async def dispatch_legacy_command(action: str) -> dict:
    """Preserve the real legacy operation and its local-origin security guard."""
    request = _active_request.get()
    if request is None or request.path not in COMMAND_PATHS:
        raise RuntimeError("System action missing authenticated request")
    if COMMAND_PATHS[request.path] != action or request.method != "POST":
        raise RuntimeError("Core system action mismatch")

    from server import system
    from studio_core.errors import ServiceError

    handlers = {
        "power_prepare": system.prepare_pc_restart_request,
        "power_restart": system.restart_pc_request,
        "power_cancel": system.cancel_pc_restart_request,
        "comfy_restart": system.restart_comfy_request,
        "comfy_stop": system.stop_comfy_request,
        "server_restart": system.restart_server_request,
        "all_restart": system.restart_all_request,
        "all_shutdown": system.shutdown_request,
    }
    response = await handlers[action](request)
    if response.status >= 400:
        message = "System command rejected" if response.status < 500 else "System command failed"
        raise ServiceError("command_rejected", message, response.status)
    body = json.loads(response.body)
    if action == "power_prepare":
        return {key: body[key] for key in ("jeton", "tut_sn", "mesgul", "geri_sn")}
    return {"ok": body["ok"], **({"geri_sn": body["geri_sn"]} if "geri_sn" in body else {})}



def register_core_system_overview(app: web.Application, *, status_provider) -> bool:
    """Mount only the three approved GET endpoints, without exposing ASGI docs.

    All requests still pass through the original aiohttp middleware. The Core
    imports are intentionally lazy so the legacy backend starts normally
    without FastAPI/httpx unless the operator opts in.
    """
    if os.environ.get(ENABLE_ENV, "").strip() != "1":
        return False

    import httpx

    from studio_core.app import create_app
    from studio_core.modules.system.service import SystemService, get_system_service

    core = create_app()
    writes_enabled = os.environ.get(WRITE_ENV, "").strip() == "1"
    core.dependency_overrides[get_system_service] = lambda: SystemService(
        status_provider, dispatch_legacy_command if writes_enabled else None
    )

    async def client_lifetime(host):
        transport = httpx.ASGITransport(app=core, raise_app_exceptions=False)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://core.internal"
        ) as client:
            host["core_asgi_client"] = client
            try:
                yield
            finally:
                del host["core_asgi_client"]

    app.cleanup_ctx.append(client_lifetime)

    async def dispatch(request: web.Request) -> web.Response:
        # The route table is exact; never forward arbitrary paths, bodies,
        # cookies or client-supplied headers into the ASGI app.
        is_read = request.path in ALLOWED_PATHS and request.method == "GET"
        is_write = (
            writes_enabled and request.path in COMMAND_PATHS and request.method == "POST"
        )
        if not (is_read or is_write):
            raise web.HTTPNotFound()
        token = _active_request.set(request)
        try:
            client = request.app["core_asgi_client"]
            if is_write:
                payload = await request.read()
                if len(payload) > 4096:
                    raise web.HTTPRequestEntityTooLarge(max_size=4096, actual_size=len(payload))
                response = await client.post(
                    request.path, content=payload,
                    headers={"content-type": "application/json"}, timeout=15.0,
                )
            else:
                response = await client.get(request.path, timeout=15.0)
        except web.HTTPException:
            raise
        except Exception:
            LOGGER.exception("In-process Core System dispatch failed")
            return web.json_response(
                {"error": {"code": "internal_error", "message": "Internal server error"}},
                status=500,
                headers={"Cache-Control": "no-store"},
            )
        finally:
            _active_request.reset(token)
        return web.Response(
            body=response.content,
            status=response.status_code,
            content_type="application/json",
            headers={"Cache-Control": "no-store"},
        )

    app.router.add_get(OVERVIEW_PATH, dispatch)
    app.router.add_get(HEALTH_PATH, dispatch)
    app.router.add_get(POWER_READINESS_PATH, dispatch)
    if writes_enabled:
        for path in COMMAND_PATHS:
            app.router.add_post(path, dispatch)
    return True

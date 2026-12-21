"""Local-only configuration editor endpoints."""
import asyncio
import json
from pathlib import Path
import subprocess
import sys
import urllib.error
import urllib.request

from aiohttp import web

from server import security
from studio_config import check_setup, config_path, load_config, save_config, validate_config

_picker_lock = asyncio.Lock()


def require_local(req):
    ip = security._ip(req)
    if not ip.is_loopback or not security._direct(req, ip):
        raise web.HTTPForbidden(text="Ayarlar yalnızca bu bilgisayardan yönetilebilir.")
    origin = req.headers.get("Origin")
    if origin and origin != f"{req.scheme}://{req.host}":
        raise web.HTTPForbidden(text="Geçersiz origin.")


async def get_settings(req):
    require_local(req)
    try:
        return web.json_response({"config": load_config(), "path": str(config_path())})
    except ValueError as exc:
        return web.json_response({"hata": str(exc)}, status=400)


async def pick_settings_path(req):
    require_local(req)
    if req.content_type != "application/json":
        raise web.HTTPUnsupportedMediaType()
    try:
        data = await req.json()
        if not isinstance(data, dict):
            raise ValueError()
        kind = data.get("kind")
        initial = data.get("initial", "")
        if kind not in ("directory", "file") or not isinstance(initial, str) or "\0" in initial or len(initial) > 4096:
            raise ValueError()
    except ValueError:
        return web.json_response({"hata": "Geçersiz dosya veya klasör seçimi."}, status=400)
    if _picker_lock.locked():
        return web.json_response({"hata": "Bir seçim penceresi zaten açık."}, status=409)

    picker = Path(__file__).resolve().parents[1] / "studio_path_picker.py"
    async with _picker_lock:
        try:
            result = await asyncio.to_thread(
                subprocess.run, [sys.executable, str(picker), kind, initial.strip()],
                capture_output=True, text=True, encoding="utf-8", check=True, timeout=300,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return web.json_response({"path": json.loads(result.stdout) or None})
        except subprocess.TimeoutExpired:
            return web.json_response({"hata": "Seçim süresi doldu."}, status=408)
        except (OSError, subprocess.CalledProcessError, ValueError):
            return web.json_response({"hata": "Seçim penceresi açılamadı. Yolu elle girebilirsiniz."}, status=503)


def validate_settings(data):
    config = validate_config(data)
    root = config["comfyui"].get("root")
    python = config["comfyui"].get("python")
    if root and not (Path(root).expanduser() / "main.py").is_file():
        raise ValueError("ComfyUI klasöründe main.py bulunamadı.")
    if python and not Path(python).expanduser().is_file():
        raise ValueError("Python dosyası bulunamadı.")
    return config


async def validate_settings_request(req):
    require_local(req)
    if req.content_type != "application/json":
        raise web.HTTPUnsupportedMediaType()
    try:
        validate_settings(await req.json())
    except (ValueError, OSError) as exc:
        return web.json_response({"hata": str(exc)}, status=400)
    return web.json_response({"ok": True})


async def put_settings(req):
    require_local(req)
    if req.content_type != "application/json":
        raise web.HTTPUnsupportedMediaType()
    from server.system import pc_busy_reasons

    if pc_busy_reasons():
        return web.json_response({"hata": "Üretim veya kuyruk etkin. Ayarları işler bitince kaydedin."}, status=409)
    try:
        config = validate_settings(await req.json())
        save_config(config)
    except (ValueError, OSError) as exc:
        return web.json_response({"hata": str(exc)}, status=400)
    return web.json_response({"ok": True, "restart_required": True})


async def check_settings(req):
    from generation import h3, music

    require_local(req)
    project = Path(__file__).resolve().parents[2]
    try:
        checks = await asyncio.to_thread(check_setup, project)
        missing = await asyncio.to_thread(h3.missing_files)
        checks.append({"name": "MiniMax H3" + (f" (eksik: {', '.join(missing)})" if missing else ""),
                       "ok": not missing, "required": False})
        for model in await asyncio.to_thread(music.available_models):
            checks.append({"name": model["name"], "ok": model["available"], "required": False})
        llm_check = await asyncio.to_thread(check_running_llm)
        if llm_check is not None:
            checks.append(llm_check)
        return web.json_response({"checks": checks})
    except (ValueError, OSError) as exc:
        return web.json_response({"hata": str(exc)}, status=400)


def check_running_llm():
    from core import state

    converter = state.cevirici
    if not converter or not converter.port:
        return None
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{converter.port}/health", timeout=2) as response:
            ok = response.status == 200
    except (OSError, urllib.error.URLError):
        ok = False
    return {"name": "LLM bağlantısı", "ok": ok, "required": False}

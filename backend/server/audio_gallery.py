"""Browse local audio outputs in the Studio gallery."""
import asyncio
from array import array
from functools import lru_cache
import subprocess
import os
from pathlib import Path
import re
import logging
import threading

from aiohttp import web
from PIL import Image

from core.state import CIKTI, read_output_metadata, write_output_metadata
from media import audio_covers
from media.dedup import unique_indices
from media.gallery import read_ratings
from generation.music import track_name

EXTENSIONS = {".flac", ".mp3", ".wav", ".ogg", ".opus", ".m4a", ".aac"}
EXCLUDED = {"_cop", "zincir", "temp", "tmp"}
_cover_lock = threading.Lock()


async def album_defaults(request):
    directory = Path(__file__).resolve().parents[2] / "frontend" / "public" / "images" / "album-defaults"
    extensions = {".webp", ".png", ".jpg", ".jpeg", ".avif", ".gif"}
    names = sorted(p.name for p in directory.iterdir()
                   if p.is_file() and not p.is_symlink() and p.suffix.lower() in extensions) if directory.is_dir() else []
    return web.json_response(names, headers={"Cache-Control": "no-store"})


def audio_path(relative):
    if not isinstance(relative, str):
        raise web.HTTPNotFound()
    path = (CIKTI / relative).resolve()
    if (not path.is_relative_to(CIKTI) or path.suffix.lower() not in EXTENSIONS
            or any(part.lower() in EXCLUDED for part in path.relative_to(CIKTI).parts)
            or not path.is_file()):
        raise web.HTTPNotFound()
    return path


def audio_items():
    items = []
    scores = read_ratings()
    for directory, folders, files in os.walk(CIKTI):
        folders[:] = [name for name in folders if name.lower() not in EXCLUDED and not name.startswith(".cover-")]
        for file in files:
            path = Path(directory) / file
            if file.startswith(".cover-"):
                continue
            if path.suffix.lower() not in EXTENSIONS or not path.is_file():
                continue
            if not path.resolve().is_relative_to(CIKTI):
                continue
            relative = path.relative_to(CIKTI)
            if any(part.lower() in EXCLUDED for part in relative.parts):
                continue
            info = read_output_metadata(path) or {}
            kind = info.get("tur")
            if kind not in ("muzik", "ses"):
                parts = relative.as_posix().lower().split("/")
                kind = "ses" if (path.suffix.lower() == ".wav" or any(
                    re.search(r"(^|[_ -])(sfx|sound|voice|ses|speech)([_ .-]|$)", part) for part in parts
                )) else "muzik"
            name = re.sub(r"_\d{5}$", "", path.stem).replace("_", " ")
            description = info.get("en") or info.get("tarif") or ""
            if re.fullmatch(r"[a-f0-9]{32}", name, re.I):
                if relative.parts[:2] == ("audio", "studio_music") and not info:
                    continue
                name = track_name(description) if description else ("Ses" if kind == "ses" else "Müzik")
            items.append({"path": relative.as_posix(), "name": info.get("title") or name,
                          "kind": kind, "time": info.get("gallery_time", path.stat().st_mtime), "score": scores.get(f"cikti/{relative.as_posix()}", 0),
                          "description": description,
                          "seconds": info.get("seconds"), "bpm": info.get("bpm"),
                          "key": info.get("key"), "model": info.get("model"), "lyrics": info.get("lyrics"),
                          "cover": str(path.stat().st_mtime_ns) if info.get("embedded_cover") else None})
    unique = {}
    for item in items:
        path = Path(item["path"])
        stem = re.sub(r"(_preview|_[0-9]{5})$", "", path.stem, flags=re.I)
        key = (path.parent.as_posix().lower(), stem.lower())
        priority = (not path.stem.lower().endswith("_preview"), path.suffix.lower() == ".mp3")
        if key not in unique or priority > unique[key][0]:
            unique[key] = (priority, item)
    ordered = sorted((item for _, item in unique.values()), key=lambda item: item["time"], reverse=True)
    return [ordered[i] for i in unique_indices([CIKTI / item["path"] for item in ordered])]


async def list_audio(request):
    return web.json_response(await asyncio.to_thread(audio_items))


def generated_covers():
    from twod import draft_jobs, store
    data = store.load()
    drafts = {**data["archived_drafts"], **data["drafts"]}
    runs = {key: tokens for key, tokens in data["draft_runs"].items()
            if drafts.get(key.split(":", 1)[0], {}).get("album_track")}
    statuses = draft_jobs.snapshot(runs)
    covers = {}
    for key in runs:
        track = drafts[key.split(":", 1)[0]]["album_track"]
        for output in statuses.get(key, {}).get("outputs", []):
            path = (CIKTI / output).resolve()
            if path.is_relative_to(CIKTI) and path.is_file() and path.suffix.lower() == ".png":
                covers.setdefault(track, {})[output] = path
    return covers


def update_cover(path, artwork, seen):
    info = read_output_metadata(path) or {}
    # Keep the original gallery timestamp independent of artwork revisions.
    info.setdefault("gallery_time", path.stat().st_mtime)
    audio_covers.write_art(path, artwork)
    info["embedded_cover"] = bool(artwork)
    info["cover_processed"] = sorted(set(info.get("cover_processed", [])) | set(seen))
    write_output_metadata(path, info)


def sync_covers():
    with _cover_lock:
        for track, covers in generated_covers().items():
            try:
                path = audio_path(track)
                info = read_output_metadata(path) or {}
                seen = set(info.get("cover_processed", []))
                pending = {key: value for key, value in covers.items() if key not in seen}
                if pending:
                    image = max(pending.values(), key=lambda value: value.stat().st_mtime_ns)
                    update_cover(path, audio_covers.jpeg_art(image.read_bytes()), covers)
            except (OSError, ValueError, web.HTTPNotFound):
                logging.getLogger(__name__).exception("Album cover could not be embedded: %s", track)


async def cover_maintenance(_app):
    async def loop():
        while True:
            try:
                await asyncio.to_thread(sync_covers)
            except Exception:
                logging.getLogger(__name__).exception("Album cover synchronization failed")
            await asyncio.sleep(15)
    task = asyncio.create_task(loop())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


async def cover_image(req):
    path = audio_path(req.query.get("path", ""))
    image = await asyncio.to_thread(audio_covers.read_art, path)
    if not image:
        raise web.HTTPNotFound()
    return web.Response(body=image, content_type="image/jpeg", headers={"Cache-Control": "no-cache"})


async def cover_update(req):
    if req.content_type == "application/json":
        data = await req.json()
        if not isinstance(data, dict) or data.get("delete") is not True:
            raise web.HTTPBadRequest()
        path = audio_path(data.get("path", ""))
        artwork = None
    else:
        path = audio_path(req.query.get("path", ""))
        reader = await req.multipart()
        part = await reader.next()
        if part is None or part.name != "cover":
            raise web.HTTPBadRequest()
        content = bytearray()
        while chunk := await part.read_chunk():
            content.extend(chunk)
            if len(content) > 12 * 1024 * 1024:
                raise web.HTTPRequestEntityTooLarge(max_size=12 * 1024 * 1024, actual_size=len(content))
        try:
            artwork = await asyncio.to_thread(audio_covers.jpeg_art, bytes(content))
        except (OSError, ValueError, Image.DecompressionBombError):
            return web.json_response({"hata": "Geçerli bir kapak görseli seçin."}, status=400)

    def save():
        with _cover_lock:
            track = path.relative_to(CIKTI).as_posix()
            update_cover(path, artwork, generated_covers().get(track, {}))
    try:
        await asyncio.to_thread(save)
    except (OSError, ValueError) as exc:
        return web.json_response({"hata": str(exc)}, status=422)
    return web.json_response({"ok": True})


async def serve_audio(req):
    return web.FileResponse(audio_path(req.match_info["path"]))


async def update_title(req):
    data = await req.json()
    title = data.get("title")
    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 80:
        return web.json_response({"hata": "Başlık 1–80 karakter olmalı."}, status=400)
    path = audio_path(data.get("path", ""))
    info = read_output_metadata(path) or {}
    info["title"] = title.strip()
    write_output_metadata(path, info)
    return web.json_response({"title": info["title"]})


_wave_slots = asyncio.Semaphore(2)


@lru_cache(maxsize=128)
def _waveform(path, modified, size):
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-protocol_whitelist", "file,pipe", "-i", str(path),
         "-vn", "-ac", "1", "-ar", "8000", "-f", "f32le", "pipe:1"],
        capture_output=True, check=True,
    )
    samples = array("f")
    samples.frombytes(result.stdout)
    count = len(samples)
    if not count:
        return {"peaks": [], "duration": 0}
    peaks = []
    for i in range(128):
        start, end = i * count // 128, (i + 1) * count // 128
        peaks.append(max((abs(v) for v in samples[start:max(start + 1, end)]), default=0))
    peak = max(peaks) or 1
    return {"peaks": [round(v / peak, 3) for v in peaks], "duration": count / 8000}


async def waveform(req):
    path = audio_path(req.query.get("path", ""))
    stat = path.stat()
    async with _wave_slots:
        try:
            data = await asyncio.to_thread(_waveform, path, stat.st_mtime_ns, stat.st_size)
        except (OSError, subprocess.CalledProcessError):
            return web.json_response({"hata": "Ses dalgası okunamadı."}, status=422)
    return web.json_response(data)

"""Local music routes for Studio."""
import asyncio
import json
import re
import shutil
import uuid
from pathlib import Path

from aiohttp import web

from core.state import CIKTI, GIRDI
from generation.music import DIRECTORY, available_models as available_music_models, track_name, voice_path
from server import audio_gallery
from jobs.queue import enqueue_job, queue_options
from twod.generation_requests import draft_tracking_requested, tracking_options

KEYS = [f"{root} {mode}" for mode in ("major", "minor")
        for root in ("C", "C#", "Db", "D", "D#", "Eb", "E", "F", "F#", "Gb", "G", "G#", "Ab", "A", "A#", "Bb", "B")]
FILE = re.compile(r"[a-f0-9]{32}_[0-9]{5}\.mp3")
VOICE_EXTENSIONS = {".wav", ".mp3", ".flac", ".ogg", ".m4a"}
VOICE_LIMIT = 25 * 1024 * 1024


def audio_header(data):
    return (data.startswith((b"fLaC", b"OggS", b"ID3"))
            or data[:4] == b"RIFF" and data[8:12] == b"WAVE"
            or data[4:8] == b"ftyp"
            or len(data) >= 2 and data[0] == 0xff and data[1] & 0xe0 == 0xe0)


async def upload_reference(req):
    try:
        if req.content_type == "application/json":
            data = await req.json()
            source = audio_gallery.audio_path(data.get("path", ""))
            suffix = source.suffix.lower()
            if suffix not in VOICE_EXTENSIONS or source.stat().st_size > VOICE_LIMIT:
                raise ValueError("Referans biçimi veya boyutu desteklenmiyor.")
            with source.open("rb") as f:
                content = f.read(VOICE_LIMIT + 1)
            label = source.name
        else:
            part = await (await req.multipart()).next()
            if part is None or part.name != "audio" or not part.filename:
                raise ValueError("Ses dosyası gerekli.")
            label = Path(part.filename).name
            suffix = Path(label).suffix.lower()
            content = bytearray()
            while chunk := await part.read_chunk():
                content.extend(chunk)
                if len(content) > VOICE_LIMIT:
                    raise ValueError("Referans en fazla 25 MB olabilir.")
        if suffix not in VOICE_EXTENSIONS or len(content) > VOICE_LIMIT or not audio_header(content):
            raise ValueError("Geçerli WAV, MP3, FLAC, OGG veya M4A dosyası seç.")
        GIRDI.mkdir(parents=True, exist_ok=True)
        name = f"studio_voice_{uuid.uuid4().hex}{suffix}"
        target = GIRDI / name
        with target.open("xb") as f:
            f.write(content)
        return web.json_response({"id": name, "name": label})
    except (ValueError, TypeError, AttributeError, OSError) as exc:
        return web.json_response({"hata": str(exc)}, status=400)


async def reference_file(req):
    try:
        return web.FileResponse(voice_path(req.match_info["name"]))
    except ValueError:
        raise web.HTTPNotFound()


async def queue_music(req):
    tracking = tracking_options(req)
    draft_tracking = draft_tracking_requested(req)
    try:
        data = await req.json()
        model = data.get("model", "ace_xl")
        description = data["description"].strip()
        title = (data.get("title") or "").strip()[:80] or track_name(description)
        lyrics = (data.get("lyrics") or "").strip()
        seconds = float(data.get("seconds", 30))
        bpm = int(data.get("bpm", 120))
        seed = data.get("seed")
        seed = int(seed) if seed is not None and seed != "" else None
        meter = str(data.get("meter", "4"))
        key = data.get("key", "E minor")
        language = data.get("language", "tr")
        voice = data.get("voice")
        reference = None
        if voice is not None:
            if not isinstance(voice, dict) or voice.get("method") != "reference" or model not in ("ace", "ace_xl"):
                raise ValueError("Bu model için vokal referansı desteklenmiyor.")
            reference = voice.get("reference_audio_id")
            voice_path(reference)
        if model == "stable" and (lyrics or seconds > 380):
            raise ValueError("Stable Audio için sözsüz üretim ve en fazla 380 saniye kullan.")
        if (meter not in ("2", "3", "4", "6") or not description or not 1 <= seconds <= 1000 or not 10 <= bpm <= 300
                or seed is not None and not 0 <= seed < 2**53 or key not in KEYS
                or not isinstance(language, str) or not re.fullmatch(r"[a-z]{2}|yue|unknown", language)):
            raise ValueError("Müzik ayarlarını kontrol et.")
        available = {m["id"]: m for m in await asyncio.to_thread(available_music_models)}
        if model not in available or not available[model]["available"]:
            raise ValueError("Seçilen müzik modeli kurulu değil.")
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError) as exc:
        return web.json_response({"hata": str(exc) or "Geçersiz müzik ayarları."}, status=400)
    args = dict(description=description, lyrics=lyrics, seconds=seconds, seed=seed, bpm=bpm,
                key=key, language=language, name=uuid.uuid4().hex, model=model, title=title, meter=meter)
    if reference:
        args["reference"] = reference
    tokens = [uuid.uuid4().hex] if draft_tracking and not tracking else []
    if tokens:
        tracking = {"takip": tokens[0], "son_zaman": None, "draft_job": True}
    id_ = enqueue_job("muzik", f"Müzik · {description}", {"ad": "muzik", **args},
                      prompt=description, settings={"tur": "muzik", **args}, **queue_options(tracking))
    return web.json_response({"id": id_, **({"draft_tokens": tokens} if tokens else {})})


async def list_music_models(request):
    return web.json_response(await asyncio.to_thread(available_music_models))


async def list_music(request):
    rows = []
    if DIRECTORY.is_dir():
        for path in sorted(DIRECTORY.glob("*.mp3"), key=lambda p: p.stat().st_mtime, reverse=True)[:30]:
            if not FILE.fullmatch(path.name):
                continue
            info = path.with_suffix(".zincir.json")
            if info.is_file():
                rows.append({"file": path.name, **json.loads(info.read_text(encoding="utf-8"))})
    return web.json_response(rows)


async def serve_music(req):
    name = req.match_info["name"]
    if not FILE.fullmatch(name):
        raise web.HTTPNotFound()
    path = (DIRECTORY / name).resolve()
    if not path.is_relative_to(DIRECTORY.resolve()) or not path.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(path)

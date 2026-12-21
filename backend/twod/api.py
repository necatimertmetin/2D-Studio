"""2D v2 HTTP uclari: /api/twod/*. studio_server main() icinde setup(app) ile eklenir."""
import asyncio
import logging
import subprocess
from contextlib import suppress

from aiohttp import web

from core.state import error_response, oturum

from . import agent, audio, draft_jobs, image, memory, presets, store, tasks, video

MAX_IMAGES = 8
_send_lock = asyncio.Lock()


async def send(request):
    clip = None
    audio_clip = None
    if request.content_type == "multipart/form-data":
        form = await request.post()
        upload = form.get("audio") or form.get("video")
        if not isinstance(upload, web.FileField):
            return error_response("Bir ses veya MP4 dosyası seç.")
        data = upload.file.read()
        if not data:
            return error_response("Dosya boş.")
        if form.get("audio") is upload:
            try:
                result = await asyncio.to_thread(subprocess.run, [
                    "ffmpeg", "-v", "error", "-protocol_whitelist", "pipe", "-i", "pipe:0", "-t", "60", "-ac", "1",
                    "-ar", "16000", "-f", "wav", "pipe:1",
                ], input=data, capture_output=True, timeout=60, check=True)
                audio_clip = result.stdout
            except (OSError, subprocess.SubprocessError):
                return error_response("Ses dosyası çözümlenemedi.")
            if not audio_clip:
                return error_response("Ses dosyası boş.")
        elif upload.filename.lower().endswith(".mp4"):
            clip = data
        else:
            return error_response("Bir MP4 dosyası seç.")
        body = {"text": form.get("text") or ("Bu sesi analiz et." if audio_clip else "Bu videoda neler olduğunu sırayla anlat."),
                "images": form.getall("images", []), "search": form.get("search") == "true",
                "interrupt": form.get("interrupt") == "true"}
    else:
        body = await request.json()
    text = str(body.get("text") or "").strip()
    if not text:
        return error_response("Boş mesaj.")
    image_ids = [str(i) for i in body.get("images") or []][:MAX_IMAGES]
    if _send_lock.locked():
        return error_response("2D'ya bir mesaj gönderiliyor.", 409)
    async with _send_lock:
        runner = request.app[tasks.RUNNER]
        if agent.is_busy() and body.get("interrupt") is True:
            await agent.interrupt()
        if agent.is_busy():
            return error_response("2D hâlâ önceki mesajla uğraşıyor.", 409)
        resume_task_id = runner.pause_for_chat()
        try:
            await agent.start_turn(text, image_ids, search=body.get("search") is True, clip=clip, audio_clip=audio_clip,
                                   runner=runner, resume_task_id=resume_task_id)
        except Exception:
            if resume_task_id:
                runner.resume_after_chat(resume_task_id)
            raise
    return web.json_response({"ok": True})


async def production_presets(request):
    try:
        values = presets.save(await request.json()) if request.method == "POST" else presets.read()
    except (KeyError, TypeError, ValueError) as error:
        return error_response(str(error))
    return web.json_response(values)


async def stop(_request):
    agent.stop()
    return web.json_response({"ok": True})


async def clear(_request):
    await asyncio.to_thread(store.clear)
    agent.stop()
    return web.json_response({"ok": True})


async def status(_request):
    data = await asyncio.to_thread(store.load)
    s = agent.status
    return web.json_response({
        "state": s["state"],
        "live": s["live"],
        "waiting": s["waiting"],
        "stage": s["stage"],
        "started_at": s["started_at"],
        "updated_at": s["updated_at"],
        "progress": s["progress"],
        "video": s.get("video", False),
        "steps": s["steps"],
        "web_results": s["web_results"],
        "session": oturum["durum"],
        "queued_jobs": agent.queued_jobs(),
        "version": data["version"],
        "draft_jobs": draft_jobs.snapshot(data.get("draft_runs", {})),
    })


async def history(_request):
    return web.json_response(await asyncio.to_thread(store.load))


async def memory_settings(request):
    if request.method == "GET":
        return web.json_response(await asyncio.to_thread(memory.load))
    body = await request.json()
    if not isinstance(body, dict) or type(body.get("version")) is not int:
        return error_response("Hafıza sürümü eksik.")
    fields = {field: body[field] for field in ("preferences", "handoff", "address_name") if field in body}
    try:
        return web.json_response(await asyncio.to_thread(memory.save, fields, version=body["version"]))
    except ValueError as exc:
        return error_response(str(exc))


async def queue_draft(request):
    """Taslak kartindaki "Siraya koy": 2D'ya yazmadan taslagi siraya koyar.
    Kart eski surumu gosteriyorsa koymaz (siraya her zaman taslagin son surumu gider)."""
    if _send_lock.locked():
        return error_response("2D'ya bir mesaj gönderiliyor veya taslak işleniyor.", 409)
    async with _send_lock:
        body = await request.json()
        draft = store.get_draft(str(body.get("draft_id") or ""))
        if not draft:
            return error_response("Bu taslak artık yok (sohbet temizlenmiş olabilir).")
        if body.get("version") != draft["version"]:
            return error_response(f"{draft['id']} taslağının daha yeni bir sürümü var (v{draft['version']}); onu kullan.")
        runner = {"video": video.queue_video, "audio": audio.queue_audio}.get(draft.get("kind"), image.queue_image)
        result, step = await runner({"draft_id": draft["id"]})
        if not step:
            return error_response(result)
        # Sohbete de duser: kullanici gorur, 2D sonraki mesajda bunun yapildigini bilir
        message = store.new_message("assistant", "", steps=[step], note=f"The user queued {draft['id']} with the button.")
        await asyncio.to_thread(store.append, message)
        return web.json_response({"ok": True, "step": step})


async def retry_cover(_request):
    if agent.is_busy() or _send_lock.locked():
        return error_response("2D çalışırken kapak yeniden denenemez.", 409)
    async with _send_lock:
        messages = store.load()["messages"]
        if len(messages) < 2 or messages[-1]["role"] != "assistant" or messages[-2]["role"] != "user":
            return error_response("Yeniden denenebilir kapak yanıtı yok.")
        track = agent.cover_track(messages[-2].get("text", ""))
        reply = agent.recover_cover_call(messages[-1].get("text", ""), track)
        if not reply:
            return error_response("Geçerli kapak araç çağrısı bulunamadı.")
        args = agent._parse_arguments(reply.tool_calls[0])
        result, draft = image.save_image_prompt(args, store.load()["epoch"])
        if not isinstance(draft, dict):
            return error_response(result)
        queued, step = await image.queue_image({"draft_id": draft["id"]})
        message = store.new_message("assistant", "" if step else queued, drafts=[draft], steps=[step] if step else [])
        await asyncio.to_thread(store.append, message)
        return web.json_response({"ok": bool(step), "draft_id": draft["id"], "result": queued})


async def archive_draft(request):
    body = await request.json()
    if (not isinstance(body, dict) or not isinstance(body.get("draft_id"), str)
            or type(body.get("version")) is not int or type(body.get("archived")) is not bool):
        return error_response("Geçersiz arşiv isteği.")
    if agent.is_busy() or _send_lock.locked():
        return error_response("2D çalışırken taslak taşınamaz.", 409)
    try:
        data = store.set_draft_archived(body["draft_id"], body["version"], body["archived"])
    except ValueError as exc:
        return error_response(str(exc), 409)
    return web.json_response(data)


async def delete_draft(request):
    body = await request.json()
    if (not isinstance(body, dict) or not isinstance(body.get("draft_id"), str)
            or type(body.get("version")) is not int):
        return error_response("Geçersiz silme isteği.")
    if agent.is_busy() or _send_lock.locked():
        return error_response("2D çalışırken taslak silinemez.", 409)
    try:
        data = store.delete_archived_draft(body["draft_id"], body["version"])
    except ValueError as exc:
        return error_response(str(exc), 409)
    return web.json_response(data)


async def favorite_draft(request):
    body = await request.json()
    if (not isinstance(body, dict) or not isinstance(body.get("draft_id"), str)
            or type(body.get("version")) is not int or type(body.get("favorite")) is not bool
            or type(body.get("tragedy", False)) is not bool
            or (body["favorite"] and body.get("tragedy", False))):
        return error_response("Geçersiz favori isteği.")
    try:
        data = store.set_draft_favorite(
            body["draft_id"], body["version"], body["favorite"], body.get("tragedy", False)
        )
    except ValueError as exc:
        return error_response(str(exc), 409)
    return web.json_response(data)


async def archive_maintenance(_app):
    async def loop():
        while True:
            await asyncio.sleep(15)
            if _send_lock.locked() or agent.is_busy():
                continue
            async with _send_lock:
                try:
                    store.auto_archive_drafts()
                    store.prune_missing_archived_outputs()
                except Exception:
                    logging.getLogger(__name__).exception("Draft archive maintenance failed")

    task = asyncio.create_task(loop())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


def setup(app):
    tasks.setup(app)
    app.cleanup_ctx.append(archive_maintenance)
    app.add_routes([
        web.get("/api/twod/presets", production_presets),
        web.post("/api/twod/presets", production_presets),
        web.post("/api/twod/send", send),
        web.post("/api/twod/stop", stop),
        web.post("/api/twod/clear", clear),
        web.post("/api/twod/queue", queue_draft),
        web.post("/api/twod/retry-cover", retry_cover),
        web.post("/api/twod/archive", archive_draft),
        web.post("/api/twod/favorite", favorite_draft),
        web.post("/api/twod/archive/delete", delete_draft),
        web.get("/api/twod/status", status),
        web.get("/api/twod/history", history),
        web.get("/api/twod/memory", memory_settings),
        web.post("/api/twod/memory", memory_settings),
    ])


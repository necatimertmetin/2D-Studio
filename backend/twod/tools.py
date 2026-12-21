"""Tool registration and dispatch for 2D."""

import asyncio

from . import audio, draft_jobs, files, image, store, video, web, task_control, tool_groups


def definitions(*, attached_images=()):
    return [*image.definitions(), image.lora_definition(), image.catalog_definition(), *audio.definitions(), *video.definitions(attached_images=attached_images), *web.definitions(), *files.definitions(),
            *task_control.definitions(), {
                "type": "function", "function": {
                    "name": "read_draft",
                    "description": "Read one saved draft when the user asks to revise or inspect it. Omit ID only for an explicit request for the latest draft.",
                    "parameters": {"type": "object", "properties": {"draft_id": {"type": "string"}}},
                },
            }, {
                "type": "function", "function": {
                    "name": "draft_status",
                    "description": "Read actual production status of a draft, not the saved prompt. Omit ID for the most recent draft.",
                    "parameters": {"type": "object", "properties": {"draft_id": {"type": "string"}}},
                },
            }, {
                "type": "function", "function": {
                    "name": "release_gpu_for_queue",
                    "description": "After queuing production, close the 2D GPU LLM session and let ComfyUI start. "
                                   "Use only when the user explicitly says to close 2D/start already queued work. "
                                   "This is not a shutdown of the Studio web server or the user's PC.",
                    "parameters": {"type": "object", "properties": {}},
                },
            }]


async def run(name, args, turn):
    """Araci calistirir. (modele donecek sonuc, kayit) doner; kayit taslak sozlugu, adim metni ya da gorsel kartlari olabilir."""
    epoch = turn["epoch"]
    if name == "select_tool_groups":
        return tool_groups.select(args, turn)
    if name == "read_draft":
        import json
        data = store.load()
        drafts = {**data["archived_drafts"], **data["drafts"]}
        draft_id = str(args.get("draft_id") or "")
        draft = drafts.get(draft_id) if draft_id else max(drafts.values(), key=lambda d: d["updated"], default=None)
        if not draft:
            return "Error: draft not found.", None
        fields = ("id", "version", "kind", "title", "prompt", "aspect", "source", "person_lora",
                  "extra_loras", "regional", "album_track", "start_image", "end_image", "audio_kind",
                  "clips", "clip_seconds", "lyrics", "language", "seconds", "bpm")
        return json.dumps({key: draft[key] for key in fields if key in draft}, ensure_ascii=False), None
    if name == "draft_status":
        data = store.load()
        drafts = {**data["archived_drafts"], **data["drafts"]}
        draft_id = str(args.get("draft_id") or "")
        draft = drafts.get(draft_id) if draft_id else max(drafts.values(), key=lambda d: d["updated"], default=None)
        if not draft:
            return "Error: draft not found.", None
        key = f"{draft['id']}:{draft['version']}"
        tokens = data["draft_runs"].get(key, [])
        info = draft_jobs.snapshot({key: tokens}).get(key)
        title = {"image": "Görsel", "video": "Video", "audio": "Müzik"}.get(draft["kind"], "Taslak")
        if not info:
            state = "Kuyruk durumu doğrulanamadı." if draft.get("queued_version") == draft["version"] else "Taslak kayıtlı, doğrulanmış üretim kaydı yok."
            return f"**{title}**\n\n{state}", None
        counts = (("Tamamlandı", info["completed"]), ("Üretimde", int(bool(info["running"]))),
                  ("Kuyrukta", info["waiting"]), ("Başarısız", info["failed"]),
                  ("İptal", info["cancelled"]), ("Doğrulanamadı", info["unknown"]))
        rows = [f"- {label} · {count}" for label, count in counts if count]
        return f"**{title} üretim durumu**\n\n" + ("\n".join(rows) or "Henüz doğrulanmış işlem yok."), None
    if name == "release_gpu_for_queue":
        from core.state import sira, calisan
        if not any(job["tur"] != "qwen" for job in sira) and not (
            calisan and calisan["tur"] != "qwen"
        ):
            return "Error: no production jobs are currently queued or running.", None
        return "GPU handoff scheduled after this reply is saved. ComfyUI will be restarted by the session manager.", "GPU devri planlandı."
    if name in task_control.NAMES:
        return await task_control.run(name, args, turn)
    if name in web.LIMITS:
        if turn["read_text"]:  # yerel metin okunduysa web'e sizmasin (files.py)
            return "Web tools are off for the rest of this message because a local text file was read.", None
        return await web.run(name, args, turn["web_used"], turn)
    if name in files.LIMITS:
        return await asyncio.to_thread(files.run, name, args, turn)
    if name == "configure_image_loras":
        return image.configure_image_loras(args, turn)
    if name == "find_image_loras":
        return image.find_image_loras(args)
    if name == "save_image_prompt":
        result = image.save_image_prompt({**args, **turn.get("next_image_loras", {})}, epoch)
        if isinstance(result[1], dict):
            turn.pop("next_image_loras", None)
        return result
    if name == "save_audio_prompt":
        return audio.save_audio_prompt(args, epoch)
    if name == "queue_audio":
        return await audio.queue_audio(args)
    if name == "liked_music":
        import json
        return json.dumps(audio.liked_music(), ensure_ascii=False), None
    if name == "queue_image":
        return await image.queue_image(args)
    if name == "save_video_prompt":
        return video.save_video_prompt(args, epoch, attached_images=turn.get("attached_images", ()))
    if name == "queue_video":
        return await video.queue_video(args)
    return f"Error: unknown tool {name}.", None

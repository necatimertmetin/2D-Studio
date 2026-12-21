"""Audio prompt drafts and music production for 2D."""
from . import store
from .generation_requests import internal_draft_request


def definitions():
    return [{
        "type": "function", "function": {
            "name": "save_audio_prompt",
            "description": "Save a sound effect, song or instrumental prompt. Write the production description in English and lyrics in the requested language.",
            "parameters": {"type": "object", "properties": {
                "kind": {"type": "string", "enum": ["sound", "song", "instrumental"]},
                "title": {"type": "string"}, "summary": {"type": "string"},
                "prompt": {"type": "string", "description": "Describe the audible result, instrumentation, dynamics and structure as appropriate."},
                "lyrics": {"type": "string"}, "language": {"type": "string"},
                "seconds": {"type": "number"}, "bpm": {"type": "integer"},
                "after_save": {"type": "string", "enum": ["draft", "queue", "start"]},
                "revises": {"type": "string"},
            }, "required": ["kind", "title", "prompt", "after_save"]},
        }
    }, {
        "type": "function", "function": {
            "name": "queue_audio", "description": "Queue an existing song or instrumental draft for ACE XL.",
            "parameters": {"type": "object", "properties": {"draft_id": {"type": "string"},
                "start_now": {"type": "boolean"}}, "required": ["draft_id"]},
        }
    }, {
        "type": "function", "function": {
            "name": "liked_music", "description": "List liked music with its metadata and exact gallery path for designing album covers. Audio has not been listened to.",
            "parameters": {"type": "object", "properties": {}},
        }
    }]


def save_audio_prompt(args, epoch):
    kind = args.get("kind")
    prompt = str(args.get("prompt") or "").strip()
    if kind not in ("sound", "song", "instrumental") or not prompt:
        return "Error: audio kind and prompt are required.", None
    try:
        seconds = float(args.get("seconds", 30))
        bpm = int(args.get("bpm", 120))
    except (ValueError, TypeError):
        return "Error: invalid duration or BPM.", None
    if not 1 <= seconds <= 1000 or not 10 <= bpm <= 300:
        return "Error: duration or BPM out of range.", None
    fields = {"kind": "audio", "audio_kind": kind, "model": "audio", "aspect": "", "prompt": prompt,
              "title": str(args.get("title") or "")[:90], "description": str(args.get("summary") or "")[:500],
              "lyrics": str(args.get("lyrics") or "") if kind == "song" else "",
              "language": str(args.get("language") or "tr"), "seconds": seconds, "bpm": bpm}
    draft = store.save_draft(fields, revises=args.get("revises") or None, epoch=epoch)
    if isinstance(draft, str):
        return f"Error: {draft}", None
    return f"Saved draft {draft['id']} (version {draft['version']}).", draft


async def queue_audio(args):
    draft = store.get_draft(str(args.get("draft_id") or ""))
    if not draft or draft.get("kind") != "audio" or draft["audio_kind"] == "sound":
        return "Error: only song and instrumental drafts can be queued here.", None
    result = await internal_draft_request("/api/muzik", json_govde={
        "model": "ace_xl", "title": draft["title"], "description": draft["prompt"],
        "lyrics": draft["lyrics"], "seconds": draft["seconds"], "bpm": draft["bpm"],
        "language": draft["language"],
    }, draft_tracking=True)
    if not isinstance(result, dict) or not result.get("draft_tokens"):
        return "Error: music queue acceptance could not be verified.", None
    store.mark_draft_queued(draft, result["draft_tokens"])
    return f"Queued music draft {draft['id']}, job {result['id']}.", f"Müzik sıraya eklendi · {draft['title']}"


def music_gallery(track=None, *, liked_only=False):
    from server.audio_gallery import audio_items
    return [{key: row.get(key) for key in ("path", "name", "description", "lyrics", "bpm", "key")}
            for row in audio_items() if row["kind"] == "muzik" and (not liked_only or row["score"] > 0)
            and (track is None or row["path"] == track)][:50]


def liked_music(track=None):
    return music_gallery(track, liked_only=True)

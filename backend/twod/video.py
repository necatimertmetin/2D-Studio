"""2D v2 video araclari: MiniMax H3 parcali video taslagi ve siraya koyma.

Prompt bicimi MiniMax'in rehberinden (docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md, I2VA modu): hizalama satiri,
integrated_multimodal_description, overall_soundscape, non_diegetic_music. H3 sesi de bu prompttan uretir.
Icerigi 2D yazar; bicimi kod kurar (tesisat). Her parca bir oncekinin son karelerinden devam eder.
"""
import json
import math
import re

from media import references as reference_library
from twod.generation_requests import draft_form, internal_draft_request
from .presets import read as read_presets, video_mp

from . import store

ALIGNMENT = 'For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.'
from .queue_notes import QUEUE_WAIT

MAX_CLIPS = 12
def definitions(*, attached_images=()):
    clip = {
        "type": "object",
        "properties": {
            "action": {"type": "string", "description": "English visual direction: concrete motion, timing, camera and final pose. Preserve requested dialogue in its original language."},
            "soundscape": {"type": "string", "description": "English description of synchronized environmental sound."},
            "music": {"type": "string", "description": "English score description, or N/A."},
        },
        "required": ["action", "soundscape"],
    }
    only_reference = len(attached_images) == 1
    start_description = (
        "Omit for a new video using the sole current attachment; the backend selects it automatically. "
        "For a revision or different reference, provide its exact library ID." if only_reference else
        "Bare library image id from Selected library image <id>."
    )
    required = ["clip_seconds", "clips", "after_save", "title", "summary"]
    required += ["complete_request"] if only_reference else ["start_image"]
    return [
        {
            "type": "function",
            "function": {
                "name": "save_video_prompt",
                "description": (
                    "Save an H3 video draft from a library image the user attached. "
                    "Use the requested positive clip duration. "
                    "Pass revises to change an existing video draft instead of making a new one. Follow the H3 writing guide in the system message."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string", "description": "A distinctive 3–7 word scene title in the user's language for the chat heading."},
                        "summary": {"type": "string", "description": "For the chat reply, describe the video in 2 concise sentences in the user's language, including the action, camera and ending."},
                        "after_save": {"type": "string", "enum": ["draft", "queue", "start"], "description": "Requested action after saving: draft only, queue only, or queue and release GPU to start rendering."},
                        "complete_request": {"type": "boolean", "description": "True only if this batch completes the entire user request; no follow-up model call is needed."},
                        "start_image": {"type": "string", "description": start_description},
                        "end_image": {"type": "string", "description": "Optional library image ID: anchor the final frame of the last clip. Use only when requested."},
                        "clip_seconds": {"type": "number", "exclusiveMinimum": 0},
                        "clips": {"type": "array", "items": clip, "minItems": 1, "maxItems": MAX_CLIPS},
                        "revises": {"type": "string"},
                    },
                    "required": required,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "queue_video",
                "description": "Queue a saved video draft. Use start_now=true only when the user explicitly requests generation to start now, not queue-only.",
                "parameters": {"type": "object", "properties": {"draft_id": {"type": "string"},
                    "start_now": {"type": "boolean", "description": "Release the GPU LLM session after replying, then allow queued ComfyUI work to start. Explicit start request only."}}, "required": ["draft_id"]},
            },
        },
    ]


def frame_alignment(action, end_seconds=None):
    if end_seconds is None:
        return ALIGNMENT
    shots = [int(n) for n in re.findall(r"\[Shot (\d+)\]", action)]
    last_shot = max(shots, default=1)
    return (f"How the reference pictures align with the target video — Picture 1 (from Shot 1) "
            f"aligns with the 0.00-second mark of the target video; Picture 2 (from Shot {last_shot}) "
            f"aligns with the {end_seconds:.2f}-second mark of the target video.")


def build_clip_prompt(clip, end_seconds=None):
    """H3 hizalama satiri ve uc ortak alan."""
    music = str(clip.get("music") or "").strip() or "N/A"
    action = re.sub(r"^(?:\[Shot 1\]\s*[-:]?\s*)+", "", str(clip["action"]).strip())
    return "\n\n".join([
        frame_alignment(action, end_seconds),
        f"integrated_multimodal_description: [Shot 1] {action}",
        f"overall_soundscape: {str(clip['soundscape']).strip()}",
        f"non_diegetic_music: {music}",
    ])


def _library_entry(image_id):
    return next((x for x in reference_library.list_references() if x["id"] == image_id), None)


def _clean_clips(items):
    clips = []
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict) and str(item.get("action") or "").strip() and str(item.get("soundscape") or "").strip():
            clips.append({"action": item["action"], "soundscape": item["soundscape"], "music": item.get("music") or ""})
    return clips[:MAX_CLIPS]


def save_video_prompt(args, epoch, *, attached_images=()):
    image_id = str(args.get("start_image") or "").strip()
    entry = _library_entry(image_id) if image_id else None
    # A single actual attachment is unambiguous for a new draft. Never ask the
    # language model to transcribe a long opaque ID just to select that image.
    if not entry and not args.get("revises") and len(attached_images) == 1:
        image_id = attached_images[0]
        entry = _library_entry(image_id)
    if not entry:
        return "Error: start_image must be the id of an attached library image.", None
    end_image = str(args.get("end_image") or "").strip()
    if end_image and not _library_entry(end_image):
        return "Error: end_image must be a library image ID.", None
    clips = _clean_clips(args.get("clips"))
    if not clips:
        return "Error: every clip needs action and soundscape.", None
    try:
        seconds = float(args.get("clip_seconds"))
    except (TypeError, ValueError):
        return "Error: clip_seconds must be a number.", None
    if not math.isfinite(seconds) or seconds <= 0:
        return "Error: clip_seconds must be positive and finite.", None
    prompts = [build_clip_prompt(c, seconds if end_image and i == len(clips) - 1 else None)
               for i, c in enumerate(clips)]
    fields = {
        "title": " ".join(str(args.get("title") or "").split()).strip("#* ")[:90],
        "description": " ".join(str(args.get("summary") or "").split())[:500],
        "kind": "video",
        "model": "h3",
        "start_image": image_id,
        "end_image": end_image or None,
        "clip_seconds": seconds,
        "clips": prompts,
        # Taslak kutusunda gorunen metin: parcalarin tamami, siraya gidenle ayni
        "prompt": "\n\n".join(f"── Parça {i} ──\n{p}" for i, p in enumerate(prompts, 1)),
        "aspect": f"{len(prompts)} × {seconds:g} sn",
    }
    draft = store.save_draft(fields, revises=args.get("revises") or None, epoch=epoch)
    if isinstance(draft, str):
        return f"Error: {draft}", None
    if draft.get("unchanged"):
        return f"{draft['id']} is already saved with exactly this content (version {draft['version']}); nothing to do.", draft
    return f"Saved video draft {draft['id']} (version {draft['version']}): {len(prompts)} clip(s) × {seconds:g} s.", draft


async def queue_video(args):
    draft = store.get_draft(str(args.get("draft_id") or ""))
    if not draft or draft.get("kind") != "video":
        return f"Error: there is no video draft {args.get('draft_id')!r}.", None
    entry = _library_entry(draft["start_image"])
    if not entry:
        return "Error: the start image is no longer in the library.", None
    prompts = list(draft["clips"])
    if draft.get("end_image"):
        last = prompts[-1]
        if last.startswith(ALIGNMENT):
            prompts[-1] = frame_alignment(last, draft["clip_seconds"]) + last[len(ALIGNMENT):]
    settings = {
        "parca_sn": draft["clip_seconds"], "parca_sayisi": len(draft["clips"]),
        "parcalar": [{"tr": "", "en": p} for p in prompts],
        "model": "h3", "mp": video_mp(), "renk": 0, "netlik": 0, "hikaye": "", "sabit": "",
        "oran": read_presets()["video_ratio"], "loralar": [], "svi": False,
    }
    image = reference_library.reference_path(entry["id"]).read_bytes()
    end_image = draft.get("end_image")
    if end_image and not _library_entry(end_image):
        return "Error: the end image is no longer in the library.", None
    result = await internal_draft_request("/api/v1/jobs/start", draft_form(**{"is": json.dumps(settings), "gorsel": image,
                                                        "bitis": reference_library.reference_path(end_image).read_bytes() if end_image else None}), draft_tracking=True)
    if not isinstance(result, dict) or result.get("ok") is not True or not result.get("draft_tokens"):
        return "Error: queue acceptance could not be verified.", None
    store.mark_draft_queued(draft, result["draft_tokens"])
    step = f"Sıraya eklendi: video · {len(draft['clips'])} parça × {draft['clip_seconds']:g} sn"
    wait = (" I will release the GPU session after this reply so ComfyUI can start the queued work."
            if args.get("start_now") is True else QUEUE_WAIT)
    return f"Queued video draft {draft['id']} (version {draft['version']}).{wait}", step


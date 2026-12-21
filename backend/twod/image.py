"""2D's Krea image writing, draft and queue tools."""

import json
from collections import Counter
import re

from twod.generation_requests import draft_form, internal_draft_request
from media import references
from lora.catalog import chat_extra_loras, chat_character_loras

from .presets import image_mp as twod_mp, read as read_presets

from . import store
from .queue_notes import QUEUE_WAIT

MAX_COUNT = 4
MIN_PROMPT_CHARACTERS = 600


def prompt_length_error(prompt, request):
    if re.search(r"\b(?:kısa|kisa|short|brief)\s+(?:bir\s+)?(?:görsel\s+)?(?:prompt|description|betimleme)", request, re.IGNORECASE):
        return None
    phrases = [" ".join(part.lower().split()) for part in re.split(r"[,;.!?]+", prompt)]
    repeated = next((phrase for phrase, count in Counter(p for p in phrases if p).items() if count >= 3), None)
    if repeated:
        return "Error: image prompt repeats the same phrase. Rewrite it once and remove duplicates."
    length = len(prompt.strip())
    if length < MIN_PROMPT_CHARACTERS:
        return (f"Error: image prompt length is {length} characters; minimum is {MIN_PROMPT_CHARACTERS}. "
                "Expand the scene with distinct visible details, then save again.")
    return None


def _tool(name, description, properties, required):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required},
        },
    }


def definitions():
    """Görsel kaydı ve kuyruk araçları."""
    prompt_props = {
        "title": {"type": "string", "description": "Short scene title in the user's language."},
        "summary": {"type": "string", "description": "One short sentence about the scene in the user's language."},
        "after_save": {"type": "string", "enum": ["draft", "queue", "start"], "description": "Requested action after saving: draft only, queue only, or queue and release GPU to start rendering."},
        "complete_request": {"type": "boolean", "description": "True only if this batch completes the entire user request; no follow-up model call is needed."},
        "count": {"type": "integer", "minimum": 1, "maximum": MAX_COUNT, "description": "Number of images when after_save queues production."},
        "prompt": {"type": "string", "description": "The full English Krea prompt, exactly what will be drawn."},
        "source": {"type": "string", "description": "Optional attached library image ID for image-to-image editing."},
        "revises": {"type": "string", "description": "Draft id (e.g. D2) when this changes an existing draft. Omit for a new image idea."},
        "album_track": {"type": "string", "description": "Exact music gallery path when designing a cover."},
    }
    return [
        _tool(
            "save_image_prompt",
            "Save a Krea image prompt as a draft the user can see; supply source for image-to-image. One call per distinct image idea. Follow the Krea writing guide. "
            "To change an existing draft, pass its id in revises: that keeps it the same draft instead of making a near-duplicate.",
            prompt_props, ["prompt", "after_save", "title", "summary"],
        ),
        _tool(
            "queue_image",
            "Queue a saved image draft. Set start_now=true ONLY when the user explicitly wants generation to start now, not when they merely request queueing.",
            {"draft_id": {"type": "string"}, "count": {"type": "integer", "minimum": 1, "maximum": MAX_COUNT},
             "start_now": {"type": "boolean", "description": "After the assistant reply, release the GPU LLM session and start queued ComfyUI work. Only when explicitly requested."}},
            ["draft_id"],
        ),
    ]


def lora_definition():
    people = chat_character_loras()
    extras = chat_extra_loras()
    prompt_props = {}
    if people:
        prompt_props["person_lora"] = {
            "type": "string",
            "description": "The requested character's LoRA. Match the character name to the profile in the system context.",
        }
        prompt_props["regional"] = {
            "type": "object",
            "description": "Use for 2 to 4 characters in one image. The top-level prompt is their shared scene. Omit person_lora and extra_loras at the top level.",
            "properties": {
                "direction": {
                    "type": "string", "enum": ["horizontal", "vertical"],
                    "description": "Horizontal is left to right (default); vertical is top to bottom.",
                },
                "boundaries": {
                    "type": "array", "items": {"type": "integer", "minimum": 5, "maximum": 95},
                    "description": "Optional cumulative split percentages, one between each pair of adjacent regions. For 30%/70%, use [30]. Omit for equal regions.",
                },
                "regions": {
                    "type": "array", "minItems": 2, "maxItems": 4,
                    "items": {
                        "type": "object",
                        "properties": {
                            "person_lora": {"type": "string"},
                            "prompt": {"type": "string", "description": "In English, what this character is visibly doing in the shared scene."},
                        },
                        "required": ["person_lora", "prompt"],
                    },
                },
            },
            "required": ["regions"],
        }
    if extras:
        prompt_props["extra_loras"] = {
            "type": "array",
            "items": {"type": "object", "properties": {"name": {"type": "string"}, "strength": {"type": "number"}},
                      "required": ["name"]},
            "description": "Optional style LoRAs, only when they clearly help.",
        }
    return _tool(
        "configure_image_loras",
        "Set character or style LoRAs for the next image save. Use IDs from the catalog. "
        "For multiple characters use regional. Call before save_image_prompt only when needed.",
        prompt_props, [],
    )


def catalog_definition():
    return _tool(
        "find_image_loras",
        "Find installed character or style LoRA IDs. Omit query to list names; search by name or description for details.",
        {"query": {"type": "string"}}, [],
    )


def find_image_loras(args):
    query = str(args.get("query") or "").strip().casefold()
    rows = []
    for key, info in chat_character_loras().items():
        profile = info.get("karakter") or {}
        name = profile.get("ad") or key
        look = " ".join((profile.get("gorunum") or "").split())
        if not query or query in f"{key} {name} {look}".casefold():
            row = {"id": key, "name": name, "kind": "character"}
            if query:
                row.update(trigger=info["tetik"], appearance=look)
            rows.append(row)
    for key, info in chat_extra_loras().items():
        note = " ".join((info.get("not") or "").split())[:160]
        if not query or query in f"{key} {note}".casefold():
            row = {"id": key, "kind": "style"}
            if query:
                row["description"] = note
            rows.append(row)
    return json.dumps(rows[:40], ensure_ascii=False), None


def configure_image_loras(args, turn):
    people = chat_character_loras()
    person = args.get("person_lora")
    if person and (not isinstance(person, str) or person not in people):
        return "Error: unknown character LoRA.", None
    extras = args.get("extra_loras") or []
    known = chat_extra_loras()
    if not isinstance(extras, list) or any(not isinstance(x, dict) or x.get("name") not in known for x in extras):
        return "Error: unknown style LoRA.", None
    regional = args.get("regional")
    if regional is not None:
        if person or extras:
            return "Error: regional cannot be combined with other LoRAs.", None
        try:
            _regional_draft(regional, people)
        except ValueError as error:
            return f"Error: {error}", None
    turn["next_image_loras"] = {"person_lora": person, "extra_loras": extras, "regional": regional}
    return "LoRA settings prepared for the next image save.", None


def context_lines():
    """Sistem metnine eklenen LoRA listesi (model ne var bilsin; kullanip kullanmamak onun karari)."""
    people = chat_character_loras()
    extras = chat_extra_loras()
    lines = ["Character profiles from the user's LoRA catalog:"]
    for lora, info in people.items():
        profile = info["karakter"] or {}
        name = profile.get("ad") or lora
        look = " ".join((profile.get("gorunum") or "").split())
        line = f'- {name} (person_lora: {lora}, trigger: "{info["tetik"]}")'
        lines.append(f"{line}. {look}" if look else line)
    if not people:
        lines.append("- none")
    for name, info in extras.items():
        note = " ".join(info["not"].split())[:160]
        lines.append(f"Style LoRA {name}" + (f": {note}" if note else ""))
    return "\n".join(lines)


def _with_trigger(prompt, trigger):
    """Start with the configured LoRA trigger, normalizing a model-written opening."""
    if not trigger:
        return prompt
    opening = rf"^(?:photo of (?:an? )?)?{re.escape(trigger)}(?=[.,:\s]|$)[.,:]?\s*"
    body = re.sub(opening, "", prompt, count=1, flags=re.IGNORECASE)
    if body != prompt:
        body = body[:1].upper() + body[1:]
    return f"Photo of {trigger}. {body}".rstrip()


def _regional_draft(regional, people):
    regions = regional.get("regions") if isinstance(regional, dict) else None
    if not isinstance(regions, list) or not 2 <= len(regions) <= 4:
        raise ValueError("regional requires 2 to 4 character regions.")
    direction = regional.get("direction", "horizontal")
    if direction not in ("horizontal", "vertical"):
        raise ValueError("direction must be horizontal or vertical.")
    boundaries = regional.get("boundaries")
    if boundaries is not None and (
        not isinstance(boundaries, list) or len(boundaries) != len(regions) - 1
        or any(type(x) is not int for x in boundaries)
        or any(b - a < 5 for a, b in zip([0, *boundaries], [*boundaries, 100]))
    ):
        raise ValueError("Provide one ordered split percentage per boundary, with at least 5% per region.")

    clean = []
    for region in regions:
        region = region if isinstance(region, dict) else {}
        person = region.get("person_lora")
        prompt = region.get("prompt")
        if not isinstance(person, str) or person not in people:
            raise ValueError(f"Unknown region character LoRA {person!r}.")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Each region needs a character prompt.")
        clean.append({"person_lora": person, "prompt": _with_trigger(prompt.strip(), people[person]["tetik"])})
    return {"direction": direction, "boundaries": boundaries, "regions": clean}


def _clean_extras(items, known):
    extras = []
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict) and item.get("name") in known:
            entry = {"name": item["name"]}
            if isinstance(item.get("strength"), (int, float)):
                entry["strength"] = max(-3.0, min(3.0, float(item["strength"])))
            extras.append(entry)
    return extras


def save_image_prompt(args, epoch):
    prompt = str(args.get("prompt") or "").strip()
    if not prompt:
        return "Error: prompt is empty.", None
    album_track = args.get("album_track")
    if album_track:
        from .audio import music_gallery
        if not any(row["path"] == album_track for row in music_gallery(album_track)):
            return "Error: album_track must be a music gallery path.", None
    # Revisions retain their LoRAs unless settings were explicitly supplied.
    previous = store.get_draft(args["revises"]) if args.get("revises") else None
    if previous and previous.get("kind") == "image" and not any(
        key in args for key in ("person_lora", "extra_loras", "regional")
    ):
        args = {**args, **{key: previous.get(key) for key in ("person_lora", "extra_loras", "regional")}}
    person = args.get("person_lora")
    people = chat_character_loras()
    if person and (not isinstance(person, str) or person not in people):
        return f"Error: unknown person LoRA {person!r}.", None
    source = str(args.get("source") or "").strip()
    if source and not any(row["id"] == source for row in references.list_references()):
        return "Error: source must be a library image ID.", None
    regional = args.get("regional")
    if source and regional is not None:
        return "Error: regional image editing is not supported.", None
    if regional is not None:
        if person or args.get("extra_loras"):
            return "Error: put character LoRAs inside regional.regions and omit extra_loras for regional images.", None
        try:
            regional = _regional_draft(regional, people)
        except ValueError as e:
            return f"Error: {e}", None
    fields = {
        "title": " ".join(str(args.get("title") or "").split()).strip("#* ")[:90],
        "description": " ".join(str(args.get("summary") or "").split())[:500],
        "kind": "image",
        "model": "krea",
        "source": source or None,
        "prompt": _with_trigger(prompt, people[person]["tetik"] if person else None),
        "aspect": "1:1" if album_track else read_presets()["image_ratio"],
        "album_track": album_track or None,
        "person_lora": person or None,
        "regional": regional,
        "extra_loras": _clean_extras(args.get("extra_loras"), chat_extra_loras()),
    }
    draft = store.save_draft(fields, revises=args.get("revises") or None, epoch=epoch)
    if isinstance(draft, str):
        return f"Error: {draft}", None
    if draft.get("unchanged"):
        return f"{draft['id']} is already saved with exactly this content (version {draft['version']}); nothing to do.", draft
    return f"Saved draft {draft['id']} (version {draft['version']}). the user sees it under your reply.", draft


def _lora_payload(draft):
    loras = []
    person = draft.get("person_lora")
    if person:
        info = chat_character_loras().get(person)
        if not info:
            raise RuntimeError(f"LoRA {person} artık yok")
        loras.append({"dosya": info["dosya"], "guc": info["guc"]})
    extras = chat_extra_loras()
    for item in draft.get("extra_loras") or []:
        info = extras.get(item["name"])
        if info:
            loras.append({"dosya": info["dosya"], "guc": item.get("strength", info["guc"])})
    return json.dumps(loras) if loras else None


async def queue_image(args):
    draft = store.get_draft(str(args.get("draft_id") or ""))
    if not draft or draft.get("kind") != "image":
        return f"Error: there is no image draft {args.get('draft_id')!r}.", None
    count = max(1, min(MAX_COUNT, int(args.get("count") or 1)))
    aspect = draft["aspect"] if draft.get("album_track") else read_presets()["image_ratio"]
    regional = draft.get("regional")
    if regional:
        people = chat_character_loras()
        regions = []
        for region in regional["regions"]:
            person = region["person_lora"]
            info = people.get(person)
            if not info:
                raise RuntimeError(f"LoRA {person} artik yok")
            regions.append({"prompt": region["prompt"], "loralar": [{"dosya": info["dosya"], "guc": info["guc"]}]})
        result = await internal_draft_request("/api/v1/images/regional-edit", json_govde={
            "sahne": draft["prompt"], "boyut": aspect, "adet": count,
            "mp": twod_mp(),
            "yon": "dikey" if regional["direction"] == "vertical" else "yatay",
            "sinirlar": regional["boundaries"], "bolgeler": regions,
        }, draft_tracking=True)
    else:
        source = draft.get("source")
        if source and not any(row["id"] == source for row in references.list_references()):
            return "Error: the source image is no longer in the library.", None
        form = draft_form(
            gorsel=references.reference_path(source).read_bytes() if source else None,
            prompt=draft["prompt"], model="krea", boyut=aspect, k2e_boyut=aspect,
            guc=0.6, loralar=_lora_payload(draft), adet=count, mp=twod_mp(),
        )
        result = await internal_draft_request("/api/v1/images/edit", form, draft_tracking=True)
    if not isinstance(result, dict) or result.get("ok") is not True or not result.get("draft_tokens"):
        return "Error: queue acceptance could not be verified.", None
    store.mark_draft_queued(draft, result["draft_tokens"])
    step = f"Sıraya eklendi: {count} görsel · {aspect}"
    wait = (" I will release the GPU session after this reply so ComfyUI can start the queued work."
            if args.get("start_now") is True else QUEUE_WAIT)
    return f"Queued draft {draft['id']} (version {draft['version']}), {count} image(s).{wait}", step


"""Yalnızca bir 2D görevinin kendi girdileri ve çıktılarıyla çalışan araçlar."""
import io
import json
import math
from pathlib import PurePath

from PIL import Image, ImageOps

from core import state
from generation import engine, h3
from generation.model_files import model_exists, model_name, registered_lora
from lora.catalog import list_image_loras, chat_extra_loras, chat_character_loras
from lora.paths import lora_files
from media import references
from llm.chat import ratio_key
from llm.api import LLM_MODELLER
from .presets import image_mp as twod_mp, video_mp, read as read_presets

from . import context, image, video
from .generation_requests import draft_form, internal_draft_request, normalize_draft_ratio


def tool(name, description, fields, required):
    return image._tool(name, description, fields, required)


TEXT = {"type": "string"}
NUMBER = {"type": "number"}
IDS = {"type": "array", "items": TEXT, "maxItems": 2}
TOOLS = [
    tool("plan", "Save or update the storyboard and continuity notes for this task.",
         {"scenes": {"type": "array", "items": TEXT, "maxItems": 12}, "continuity": TEXT}, ["scenes"]),
    tool("checkpoint", "Record a consequential directing decision and the concrete next action. "
         "Use when changing direction, choosing a technique, or reaching a production milestone.",
         {"decision": TEXT, "reason": TEXT, "next_action": TEXT}, ["decision", "reason", "next_action"]),
    tool("render_image", "Generate an image, or edit an image with source. Use stable scene labels. "
         "Use person_loras catalog keys for person_lora and filenames from loras for loras[].name. "
         "Use retry=true when revising a failed or rejected attempt; use distinct labels for planned candidates.",
         {"label": TEXT, "model": TEXT, "prompt": TEXT, "aspect": TEXT, "source": TEXT,
          "person_lora": TEXT, "loras": {"type": "array", "items": {"type": "object", "properties": {"name": TEXT, "strength": NUMBER}, "required": ["name"]}},
          "retry": {"type": "boolean"}}, ["label", "model", "prompt", "aspect"]),
    tool("render_video", "Render ordered clips from a task image or continue from the last frame of a task video. "
         "Omit source to use the pinned or currently selected asset. Optional end_image anchors the last frame. Each clip counts as one generation.",
         {"label": TEXT, "model": TEXT, "source": TEXT, "end_image": TEXT, "seconds": NUMBER,
          "clips": {"type": "array", "items": {"type": "object", "properties": {"action": TEXT, "soundscape": TEXT, "music": TEXT},
                                               "required": ["action", "soundscape"]}},
          "retry": {"type": "boolean"}}, ["label", "model", "seconds", "clips"]),
    tool("inspect", "Ask to see up to two task assets in the next round. Video is sampled with still frames.", {"ids": IDS}, ["ids"]),
    tool("review", "Store concrete observations, defects and a revision direction for the assets you saw. "
         "Include best to select a winner from this comparison.",
         {"ids": IDS, "observations": TEXT, "best": TEXT, "next_change": TEXT}, ["ids", "observations"]),
    tool("finish", "Write the final Turkish report, including what is incomplete or still uncertain.",
         {"report": TEXT}, ["report"]),
]


def inventory():
    loras = lora_files()
    registered = {}
    folders = {"ckpt_name": ("checkpoints",), "unet_name": ("diffusion_models", "unet"),
               "clip_name": ("text_encoders", "clip"), "vae_name": ("vae",)}

    def installed(nodes):
        for node in nodes:
            if not isinstance(node, dict):
                continue
            for key, filename in node.get("inputs", {}).items():
                if not isinstance(filename, str):
                    continue
                if key == "lora_name" and not lora_installed(filename):
                    return False
                if key in folders and not model_exists(engine.KOK, folders[key], filename, engine.SUNUCU, registered):
                    return False
        return True

    def lora_installed(name):
        name = model_name("loras", name)
        return name in loras or registered_lora(name, engine.SUNUCU, registered) is not None

    models = {name: {"kind": "image", "loras": not config.get("lorasiz", False)}
              for name, config in engine.DUZENLE_MODELLER.items() if installed(config["yukle"].values())}
    models.update({name: {"kind": "edit", "loras": True} for name, (_, lora) in engine.KREA2EDIT.items()
                   if lora_installed(lora) and installed(engine.krea2edit_wf("", "", 0, name).values())})
    if "h3" in engine.MODELLER and not h3.missing_files(registered):
        models["h3"] = {"kind": "video", "max_seconds": None}
    # Wan's loaders come from the selected native workflow, including local overrides.
    try:
        workflow = engine.load_saved_i2v_workflow()
    except (OSError, ValueError, SystemExit):
        workflow = None
    if isinstance(workflow, dict) and workflow and installed(workflow.values()):
        models.update({name: {"kind": "video", "max_seconds": [5, 5]} for name, config in engine.MODELLER.items()
                       if name != "h3" and all(lora_installed(filename)
                                               for filename in (config or {}).get("lora", {}).values())})
    return {"models": models, "loras": [row["dosya"] for row in list_image_loras()],
            "person_loras": list(chat_character_loras()),
            "llms": {key: {"name": entry[0], "vision": entry[2].is_file()}
                     for key, entry in LLM_MODELLER.items() if entry[1].is_file()}}


def field(args, name, limit=4000):
    value = args.get(name)
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"{name} gerekli (en fazla {limit} karakter).")
    return value.strip()


def asset_frames(asset):
    if asset["kind"] == "reference":
        root = references.LIB.resolve()
        paths = [references.reference_path(asset["path"]).resolve()]
    elif asset["kind"] == "image":
        path = state.resolve_output_path(asset["path"])
        return [path] if path and path.is_file() else []
    else:
        root = state.ISLER.resolve()
        folder = (root / asset["path"]).resolve()
        if not folder.is_relative_to(root):
            return []
        parts = sorted(p for p in folder.glob("p[0-9][0-9]") if (p / "tamam").exists())
        if not parts:
            return []
        first = sorted(parts[0].glob("[0-9]*.png"))
        last = sorted(parts[-1].glob("[0-9]*.png"))
        paths = [p.resolve() for p in (first[:1] + last[-1:])]
    return [p for p in dict.fromkeys(paths) if p.is_relative_to(root) and p.is_file()]


def vision_parts(assets, ids):
    parts, seen = [], []
    for asset_id in ids:
        paths = asset_frames(assets[asset_id])
        if len(ids) > 1:
            paths = paths[-1:]
        loaded = False
        for path in paths:
            try:
                with Image.open(path) as frame:
                    thumbnail = ImageOps.exif_transpose(frame).convert("RGB")
                    thumbnail.thumbnail((context.THUMBNAIL_SIZE, context.THUMBNAIL_SIZE))
                    buffer = io.BytesIO()
                    thumbnail.save(buffer, "JPEG", quality=85)
            except OSError:
                continue
            parts.extend([{"type": "text", "text": f"Visual reference {asset_id} ({assets[asset_id]['kind']})"},
                          context.image_part(buffer.getvalue())])
            loaded = True
        if loaded:
            seen.append(asset_id)
    return parts, seen


def production(task, name, args, catalog=None):
    available = catalog if catalog is not None else inventory()
    model = field(args, "model", 80)
    config = available["models"].get(model)
    label = field(args, "label", 90)
    if not config:
        raise ValueError("Model bu görev için kurulu değil.")
    source = args.get("source")
    if (name == "render_video" or config["kind"] == "edit") and not source:
        source = task.get("pinned") or task["selected"]
    asset = task["assets"].get(source)
    if source and not asset:
        raise ValueError("Kaynak bu göreve ait olmalı.")
    if name == "render_image":
        if config["kind"] not in ("image", "edit") or (config["kind"] == "edit" and not asset):
            raise ValueError("Bu model/görsel kaynağı ikilisi desteklenmiyor.")
        aspect = ratio_key(args.get("aspect"))
        if not aspect or "_" in aspect or aspect == "4k":
            raise ValueError("Temel bir en-boy oranı seç.")
        person = args.get("person_lora")
        people = chat_character_loras()
        if person and person not in people:
            person = next((key for key, row in people.items() if row["dosya"] == person), person)
        if person and person not in people:
            raise ValueError("Karakter LoRA'sı katalogda bulunamadı.")
        extras = chat_extra_loras()
        filenames = {PurePath(filename).stem: filename for filename in available["loras"]}
        loras = []
        requested = args.get("loras", [])
        if not isinstance(requested, list) or len(requested) > 4:
            raise ValueError("En fazla dört ek LoRA seçilebilir.")
        for item in requested:
            if not isinstance(item, dict):
                raise ValueError("LoRA adı ve gücü gerekli.")
            filename = field(item, "name", 256)
            info = extras.get(filename)
            if info:
                filename = info["dosya"]
            elif filename not in available["loras"]:
                filename = filenames.get(filename, filename)
            if filename not in available["loras"]:
                raise ValueError(f"LoRA bulunamadı: {filename}")
            strength = float(item.get("strength", info["guc"] if info else 1))
            if not math.isfinite(strength) or not -3 <= strength <= 3:
                raise ValueError("LoRA gücü -3 ile 3 aralığında olmalı.")
            loras.append({"dosya": filename, "guc": strength})
        if (person or loras) and not config["loras"]:
            raise ValueError("Seçilen model LoRA desteklemiyor.")
        trigger = None
        if person:
            info = chat_character_loras()[person]
            loras.insert(0, {"dosya": info["dosya"], "guc": info["guc"]})
            trigger = info["tetik"]
        return {"kind": "image", "label": label, "cost": 1, "source": source,
                "settings": {"prompt": image._with_trigger(field(args, "prompt"), trigger),
                             "model": model, "boyut": aspect, "k2e_boyut": aspect,
                             "mp": twod_mp(), "loralar": json.dumps(loras), "adet": 1}}

    if config["kind"] != "video" or not asset:
        raise ValueError("Kurulu video modeli ve göreve ait başlangıç karesi gerekli.")
    end_image = args.get("end_image")
    if end_image and (end_image not in task["assets"] or task["assets"][end_image]["kind"] not in ("image", "reference")):
        raise ValueError("End image must be an image belonging to this task.")
    clips = args.get("clips")
    if not isinstance(clips, list) or not 1 <= len(clips) <= 6 or any(not isinstance(clip, dict) for clip in clips):
        raise ValueError("1–6 video parçası ver.")
    seconds = float(args.get("seconds") or 0)
    maximum = config["max_seconds"]
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("Parça süresi pozitif ve sonlu olmalı.")
    if maximum is not None and seconds > maximum[len(clips) > 1]:
        raise ValueError(f"Bu modelde parça süresi en fazla {maximum[len(clips) > 1]} sn olmalı.")
    prompts = []
    for clip in clips:
        action, sound = field(clip, "action", 2500), field(clip, "soundscape", 900)
        prompts.append(video.build_clip_prompt({"action": action, "soundscape": sound, "music": str(clip.get("music") or "")[:300]})
                       if model == "h3" else action)
    return {"kind": "video", "label": label, "cost": len(clips), "source": source,
            **({"end_image": end_image} if end_image else {}),
            "settings": {"parca_sn": seconds, "parca_sayisi": len(clips),
                         "parcalar": [{"tr": "", "en": prompt} for prompt in prompts],
                         "model": model, "mp": video_mp() if model == "h3" else 0.38, "svi": False, "renk": 0}}


async def enqueue(task, pending):
    source = task["assets"].get(pending["source"])
    settings = pending["settings"]
    fields = {}
    if source:
        frames = asset_frames(source)
        if not frames:
            raise ValueError("Kaynak kare artık bulunamıyor.")
        fields["gorsel"] = frames[-1].read_bytes()
    if pending["kind"] == "video":
        if pending.get("end_image"):
            frames = asset_frames(task["assets"][pending["end_image"]])
            if not frames:
                raise ValueError("End image is no longer available.")
            fields["bitis"] = frames[-1].read_bytes()
        aspect = read_presets()["video_ratio"]
        endpoint = "/api/v1/jobs/start"
        fields["is"] = json.dumps(dict(settings, oran=aspect, hikaye=task["goal"]))
    else:
        endpoint = "/api/v1/images/edit"
        settings = dict(settings, boyut=read_presets()["image_ratio"], k2e_boyut=read_presets()["image_ratio"])
        fields.update(settings)
    await internal_draft_request(endpoint, draft_form(**fields), tracking=pending["token"], deadline=task["deadline"])

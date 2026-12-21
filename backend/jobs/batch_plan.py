"""Mixed batch plans use the same persistent queue and production receipts as 2D."""
import io
import json
import math
import re
from uuid import uuid4

from aiohttp import web

from core import state
from generation import engine, h3
from jobs import queue
from lora.catalog import list_image_loras
from media import references


def plan(body):
    rows = body["isler"]
    ids = {}
    result = []
    available = {x["dosya"] for x in list_image_loras()}
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"Job {index}: object required.")
        name = row.get("id", f"job{index}")
        kind = row.get("tur", "t2i")
        if kind in ("i2va", "flfva"):
            kind = "i2v" if kind == "i2va" else "flf"
        if not isinstance(name, str) or not re.fullmatch(r"[\w-]{1,64}", name) or name in ids:
            raise ValueError(f"Job {index}: unique id required.")
        if kind not in ("t2i", "i2i", "i2v", "flf"):
            raise ValueError(f"{name}: unsupported tur.")
        prompt = row.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError(f"{name}: prompt required.")
        sound, music = row.get("ses"), row.get("muzik")
        if sound is not None or music is not None:
            if kind not in ("i2v", "flf") or any(v is not None and not isinstance(v, str) for v in (sound, music)):
                raise ValueError(f"{name}: invalid audio prompt.")
            prompt = "\n\n".join([prompt, f"overall_soundscape: {sound or 'Natural ambient sound.'}", f"non_diegetic_music: {music or 'N/A'}"])
        count = row.get("adet", 1)
        if type(count) is not int or not 1 <= count <= 50 or (kind in ("i2v", "flf") and count != 1):
            raise ValueError(f"{name}: invalid adet.")
        model = row.get("model", "h3" if kind in ("i2v", "flf") else "krea")
        aspect = row.get("boyut", "16:9")
        if aspect not in engine.BOYUTLAR:
            raise ValueError(f"{name}: invalid boyut.")
        video = kind in ("i2v", "flf")
        if video:
            mp = float(row.get("mp", body.get("mp", h3.VARSAYILAN_MP)))
            seconds = float(row.get("sn", 5))
            if (model != "h3" or not math.isfinite(mp) or mp <= 0 or not math.isfinite(seconds) or seconds <= 0):
                raise ValueError(f"{name}: invalid H3 model, mp or sn.")
        elif model not in engine.DUZENLE_MODELLER and (kind != "i2i" or model not in engine.KREA2EDIT):
            raise ValueError(f"{name}: invalid image model.")
        seed = row.get("seed")
        if seed is not None and (type(seed) is not int or not 0 <= seed <= 2**64-count):
            raise ValueError(f"{name}: invalid seed.")
        inputs = {}
        for field, key in (("gorsel", "kaynak"), ("bitis", "bitis")):
            ref = row.get(key)
            required = field == "gorsel" and kind != "t2i" or field == "bitis" and kind == "flf"
            if not required:
                if ref is not None:
                    raise ValueError(f"{name}: {key} is not supported for this type.")
                continue
            if not isinstance(ref, dict):
                raise ValueError(f"{name}: {key} required.")
            if "is" in ref:
                parent = ids.get(ref["is"]) if isinstance(ref["is"], str) else None
                if parent is None or len(parent) != 1:
                    raise ValueError(f"{name}: reference must name an earlier single-output job.")
                frame = ref.get("kare", "son")
                if frame not in ("ilk", "son"):
                    raise ValueError(f"{name}: invalid frame.")
                inputs[field] = {"token": parent[0]["token"], "video": parent[0]["video"], "frame": frame}
            elif isinstance(ref.get("kutuphane"), str) and re.fullmatch(r"[0-9a-f]{40}", ref["kutuphane"]):
                if not references.reference_path(ref["kutuphane"]).is_file():
                    raise ValueError(f"{name}: library image not found.")
                inputs[field] = {"library": ref["kutuphane"]}
            else:
                raise ValueError(f"{name}: invalid source.")
        loras = row.get("loralar", [])
        if not isinstance(loras, list) or (loras and (video or engine.DUZENLE_MODELLER.get(model, {}).get("lorasiz"))):
            raise ValueError(f"{name}: invalid LoRAs.")
        for item in loras:
            if not isinstance(item, dict) or item.get("dosya") not in available or not math.isfinite(float(item["guc"])):
                raise ValueError(f"{name}: invalid LoRA.")
        jobs = []
        for n in range(count):
            if video:
                config = {"model": model, "parca_sn": seconds, "parca_sayisi": 1, "parcalar": [{"tr": "", "en": prompt}],
                          "renk": 0, "mp": mp, "oran": aspect, "svi": False, "seed": seed}
            else:
                strength = float(row.get("guc", 0.6))
                if not math.isfinite(strength):
                    raise ValueError(f"{name}: invalid guc.")
                config = {"prompt": prompt, "model": model, "boyut": aspect, "k2e_boyut": aspect,
                          "loralar": json.dumps(loras), "guc": str(strength), "adet": "1"}
                if seed is not None:
                    config["seed"] = str(seed+n)
                resolution = row.get("mp", body.get("mp"))
                if resolution is not None:
                    if not 0.25 <= float(resolution) <= 16:
                        raise ValueError(f"{name}: invalid mp.")
                    config["mp"] = str(resolution)
            jobs.append({"name": name, "token": uuid4().hex, "video": video, "kind": kind, "fields": config,
                         "sources": inputs, "prompt": prompt})
        ids[name] = jobs
        result.extend(jobs)
    if len(result) > 500:
        raise ValueError("At most 500 jobs.")
    return result


def dependencies(job):
    for ref in job["sources"].values():
        if "token" not in ref:
            continue
        receipt = queue.read_tracking(ref["token"])
        if receipt is None:
            if queue.is_tracking(ref["token"]):
                return "waiting"
            raise ValueError("Dependency was removed.")
        if not receipt.get("cikti") or receipt.get("hata"):
            raise ValueError("Dependency failed or was cancelled.")
    return "ready"


def source(ref):
    if "library" in ref:
        root = references.LIB.resolve()
        path = references.reference_path(ref["library"]).resolve()
        if not path.is_relative_to(root):
            raise ValueError("Invalid library path.")
    else:
        receipt = queue.read_tracking(ref["token"])
        output = receipt["cikti"]
        if ref["video"]:
            root = state.ISLER.resolve()
            folder = (root / output).resolve()
            if not folder.is_relative_to(root):
                raise ValueError("Invalid output path.")
            parts = sorted(p for p in folder.glob("p[0-9][0-9]") if (p / "tamam").is_file())
            if not parts:
                raise ValueError("Dependency video has no finished frames.")
            first = ref["frame"] == "ilk"
            frames = sorted((parts[0] if first else parts[-1]).glob("[0-9]*.png"))
            path = frames[0 if first else -1].resolve() if frames else None
            if path is None or not path.is_relative_to(root):
                raise ValueError("Dependency frame is missing.")
        else:
            path = state.resolve_output_path(output)
    if path is None or not path.is_file():
        raise ValueError("Dependency output is missing.")
    return web.FileField("gorsel", path.name, io.BytesIO(path.read_bytes()), "image/png", {})


async def prepare(row, image_enqueue, video_enqueue):
    job = row["yap"]["job"]
    if dependencies(job) == "waiting":
        return None
    form = {key: source(ref) for key, ref in job["sources"].items()}
    staged = []
    tracking = {"takip": job["token"], "son_zaman": None}
    if job["video"]:
        form["is"] = json.dumps(job["fields"])
        response = await video_enqueue(form, tracking, hedef=staged)
    else:
        form.update(job["fields"])
        response = await image_enqueue(form, tracking, hedef=staged)
    if response.status != 200 or len(staged) != 1:
        raise ValueError(json.loads(response.body).get("hata", "Production validation failed."))
    concrete = staged[0]
    concrete.update(id=row["id"], batch=True, batch_kind=job.get("kind"))
    return concrete


def submit(body):
    jobs = plan(body)
    staged = []
    for job in jobs:
        fields = job["fields"]
        if job["video"]:
            setting = dict(tur="zincir", model=fields["model"], mp=fields["mp"], parcalar=fields["parcalar"],
                        sureler=[fields["parca_sn"]], bitis_var=job["kind"] == "flf")
        else:
            setting = dict(tur="duzenle", model=fields["model"], en=job["prompt"],
                        boyut=fields["boyut"] if job["kind"] == "t2i" else None,
                        mp=float(fields["mp"]) if "mp" in fields else None,
                        loralar=[dict(ad=l["dosya"], guc=float(l["guc"])) for l in json.loads(fields["loralar"])])
        queue.enqueue_job("toplu", f"{job['name']} - {job['prompt']}", {"ad": "batch_prepare", "job": job},
                          prompt=job["prompt"], settings=setting, tracking=job["token"], target=staged)
        staged[-1]["batch"] = True
        staged[-1]["batch_kind"] = job["kind"]
    queue.sira.extend(staged)
    try:
        queue.save_queue()
    except OSError:
        for row in staged:
            queue.sira.remove(row)
        raise
    return {"ok": True, "is": len(body["isler"]), "adet": len(jobs),
            "kuyruk": [{"id": r["id"], "is": j["name"], "takip": j["token"]} for r, j in zip(staged, jobs)]}

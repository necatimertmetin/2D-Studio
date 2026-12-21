"""Zincir Web'in galerisi: ciktilar, isler, puanlar, begenilen promptlar, sahne gorselleri, detay/sil, kapaklar ve dosya sunumu.
studio_server.py bolme 5. adim (2026-11-25), yalniz tasima. studio_server'i import etmez (studio_server __main__ olarak calisir)."""
from core.compatibility import legacy_parameters
import asyncio
import collections
import glob
import hashlib
import io
import json
import os
import re
import shutil
import socket
import struct as _struct
import subprocess
import time
from pathlib import Path
from urllib.parse import quote

from PIL import Image, ImageOps
from aiohttp import web

from generation import engine as pipeline_engine
from media import audio_covers
from media import references as reference_library
from media.dedup import unique_indices
from core import state as runtime_state
from generation.comfy import job_fps, summarize_job
from core.state import (
    BEKCI, CIKTI, CIKTI_UZANTI, COP, GIRDI, ISLER, IS_ADI, KAPAK, OTO_BEGEN, PANO, PANO_TUREV, PROMPTLAR, PUANLAR,
    SAHNE_GORSEL, SAHNE_NO, ZINCIR_CIKTILARI, resolve_output_path, read_output_metadata, durum, error_response, resolve_source_video, save_scene_image, save_scene_source, scene_sources, local_ip,
)
from jobs.queue import prompt_title, queue_image, queue_cover, enqueue_job
from lora.catalog import list_image_loras
from lora.paths import lora_files

kapak_sirasi = asyncio.Semaphore(2)  # ComfyUI calisirken islemciyi bogmasin


def jobs_overview():
    return [summarize_job(a) for a in sorted((p.parent.name for p in ISLER.glob("*/is.json")), reverse=True)]


async def list_jobs_request(request):
    return web.json_response(await asyncio.to_thread(jobs_overview))


VIDEO_KARESI = re.compile(r"f_\d{5}_\.png")  # galeride gizlenen video kareleri


def read_ratings():
    return json.loads(PUANLAR.read_text(encoding="utf-8")) if PUANLAR.exists() else {}


def rating_key(o):
    if o.get("referans_id"):
        return f"referans/{o['referans_id']}"
    return f"is/{o['is_']}" if o.get("is_") else f"cikti/{o['yol']}"


def delete_rating(key):
    record_data = read_ratings()
    if record_data.pop(key, None) is not None:
        PUANLAR.write_text(json.dumps(record_data, ensure_ascii=False, indent=1), encoding="utf-8")


def gallery_items():
    """Butun ciktilar, yeniden eskiye. "model" + "prompt": begenilebilen prompt (zincirde senin yazdigin, duzenlemede tr ya da en)."""
    ogeler = []
    # Ayni dosya kutuphanede hardlink olarak da bulunabilir.
    kutuphane_idleri = {}
    for p in pipeline_engine.LIB.glob("*.png"):
        try:
            info = p.stat()
        except FileNotFoundError:
            continue
        if info.st_ino:
            kutuphane_idleri[info.st_dev, info.st_ino] = p.stem
    for p in CIKTI.rglob("*"):
        if p.suffix.lower() in CIKTI_UZANTI and not any(p.is_relative_to(z) for z in (*ZINCIR_CIKTILARI, COP, pipeline_engine.VIDEOLAR)):  # videolar: is klasorundekilerin hardlink'i, galeride zaten is olarak var
            if p.parent == PANO and p.stem.endswith(PANO_TUREV):
                continue
            if VIDEO_KARESI.fullmatch(p.name):  # test scriptlerinin video kareleri (f_00001_.png); videonun kendisi gorunur
                continue
            info = p.stat()
            oge = {"yol": p.relative_to(CIKTI).as_posix(), "video": p.suffix.lower() in (".mp4", ".webm"), "zaman": info.st_mtime}
            if not oge["video"] and (kutuphane_id := kutuphane_idleri.get((info.st_dev, info.st_ino))):
                oge["kutuphane_id"] = kutuphane_id
            if p.parent == PANO:
                oge["pano"] = True
            d = read_output_metadata(p)
            if d and d.get("yuklendi"):
                oge["yuklendi"] = d["yuklendi"]
            if d:  # bu siteden yapilan is: Isler listesinde de gorunur
                oge.update(tur="t2i" if d.get("boyut") else d["tur"], metin=d.get("tr") or d.get("en") or d.get("tarif") or "")
                if d["tur"] == "duzenle":
                    oge.update(model=d["model"], prompt=oge["metin"].strip())
                elif d["tur"] == "ses" and d.get("tarif"):  # ses promptlari modelden bagimsiz tek grupta
                    oge.update(model="ses", prompt=d["tarif"].strip())
            ogeler.append(oge)
    for j in ISLER.glob("*/is.json"):
        name = j.parent.name
        d = json.loads(j.read_text(encoding="utf-8"))
        ilk = d["parcalar"][0]["tr"] or d["parcalar"][0]["en"]
        prompt = {"model": d.get("model", "wan"), "prompt": (d.get("hikaye") or ilk).strip()}  # eski islerde model ve hikaye yok
        surumler = sorted(j.parent.glob(f"{glob.escape(name)}*.mp4"), key=lambda p: p.stat().st_mtime)
        if surumler:  # en son uretilen surum (RIFE / sesli) one cikar
            ogeler.append({"is_": name, "dosya": surumler[-1].name, "video": True, "zaman": surumler[-1].stat().st_mtime, "metin": ilk, **prompt})
        elif not (durum["calisiyor"] and durum["klasor"] == name) and (j.parent / "p01" / "tamam").exists():
            # yarim kalmis is (devam edilebilsin diye); calisan ya da hic parcasi bitmemis is gorunmez
            ogeler.append({"is_": name, "dosya": "baslangic.png", "video": False, "yarim": True, "zaman": j.stat().st_mtime, "metin": ilk, **prompt})
    for ref in reference_library.list_references(galeri=True):
        ogeler.append({"referans_id": ref["id"], "video": False, "zaman": ref["ekleme"],
                      "yuklendi": ref["ad"] or "Referans görsel"})
    ogeler = attach_vr_variants(ogeler)
    puanlar = read_ratings()
    for o in ogeler:
        o["puan"] = puanlar.get(rating_key(o), 0)
    ogeler.sort(key=lambda o: o["zaman"], reverse=True)
    return ogeler


def attach_vr_variants(ogeler):
    """"sbs": videonun 3D VR kopyasi (VR modunda "3D oynaticida ac" icin). Eski 2.5D RGBD dosyalari galeride gizli kalir."""
    sbs = {}
    for p in (CIKTI / "vr").glob("*_LRF_Full_SBS.mp4"):
        sbs[p.stem.removesuffix("_LRF_Full_SBS")] = p.relative_to(CIKTI).as_posix()
    for o in ogeler:
        name = Path(o.get("dosya") or o.get("yol") or "").stem.removesuffix("_LRF_Full_SBS")
        if o["video"] and name in sbs:
            o["sbs"] = sbs[name]
    return [o for o in ogeler if not Path(o.get("yol") or "").stem.endswith("_RGBD")]


VIDEO_BILGI = {}  # yol -> (mtime, {fps, sure, ses}); galeri filtreleri icin, ffprobe her videoya bir kere


@legacy_parameters(yol="path")
def video_info(path):
    timestamp = path.stat().st_mtime
    if VIDEO_BILGI.get(path, (None,))[0] != timestamp:
        cikti_ = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,avg_frame_rate:format=duration", "-of", "json", str(path)],
                                capture_output=True, text=True).stdout
        j = json.loads(cikti_ or "{}")  # yazilmakta olan ya da bozuk dosyada ffprobe bos doner
        akislar = j.get("streams", [])
        pay, _, payda = next((a["avg_frame_rate"] for a in akislar if a["codec_type"] == "video"), "0/0").partition("/")
        VIDEO_BILGI[path] = (timestamp, {"fps": round(int(pay) / int(payda)) if int(payda) else 0,
                                    "sure": float(j.get("format", {}).get("duration", 0)),
                                    "ses": any(a["codec_type"] == "audio" for a in akislar)})
    return VIDEO_BILGI[path][1]


def galeri():
    ogeler = gallery_items()
    yollar = [reference_library.reference_path(o["referans_id"]) if "referans_id" in o else
              ISLER / o["is_"] / o["dosya"] if "is_" in o else CIKTI / o["yol"] for o in ogeler]
    ogeler = [ogeler[i] for i in unique_indices(yollar)]
    for o in ogeler:
        if o["video"]:
            o.update(video_info(ISLER / o["is_"] / o["dosya"] if "is_" in o else CIKTI / o["yol"]))
    return ogeler


async def list_gallery_request(request):
    return web.json_response(await asyncio.to_thread(galeri))


async def rate_gallery_item(req):
    """{is_ | yol | referans_id, puan}: 2 extra comedy, 1 begendim, -1 begenmedim, 0 puani kaldirir."""
    g = await req.json()
    if g.get("referans_id"):
        if not reference_library.valid_reference_path(g["referans_id"]):
            return error_response("Referans görsel bulunamadı.", 404)
    elif g.get("is_"):
        if not IS_ADI.fullmatch(g["is_"]) or not (ISLER / g["is_"] / "is.json").exists():
            return error_response("İş bulunamadı.", 404)
    elif not resolve_output_path(g.get("yol", "")):
        return error_response("Dosya bulunamadı.", 404)
    if g.get("puan") not in (2, 1, -1, 0):
        return error_response("Geçersiz puan.")
    key, record_data = rating_key(g), read_ratings()
    if g["puan"]:
        record_data[key] = g["puan"]
    else:
        record_data.pop(key, None)
    PUANLAR.write_text(json.dumps(record_data, ensure_ascii=False, indent=1), encoding="utf-8")
    return web.json_response({"ok": True})


async def frame_request(req):
    """Galerideki videonun t. saniyesindeki karesi (PNG); o kareden yeni zincir icin."""
    video = resolve_source_video(req.query)
    if not video:
        raise web.HTTPNotFound()
    r = await asyncio.to_thread(subprocess.run, ["ffmpeg", "-loglevel", "error", "-ss", str(max(0.0, float(req.query.get("t", 0)))), "-i", str(video),
                                                 "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-"], capture_output=True)
    if not r.stdout:
        raise web.HTTPNotFound()
    return web.Response(body=r.stdout, content_type="image/png")


@legacy_parameters(metin="text")
def prompt_key(model, text):
    return f"{model}\n{text}"


def read_prompts():
    return json.loads(PROMPTLAR.read_text(encoding="utf-8")) if PROMPTLAR.exists() else {"liste": [], "gizli": []}


def write_prompts(record):
    PROMPTLAR.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")


def promptlar():
    """Begenilen promptlar, her biri o promptla uretilen ciktilariyla; OTO_BEGEN kez kullanilan prompt kendiliginden eklenir."""
    kayit, medya = read_prompts(), {}
    for o in gallery_items():
        if o.get("prompt") and not o.get("yarim"):
            medya.setdefault(prompt_key(o["model"], o["prompt"]), []).append(o)
    var = {prompt_key(p["model"], p["metin"]) for p in kayit["liste"]}
    yeni = [k for k, l in medya.items() if len(l) >= OTO_BEGEN and k not in var and k not in kayit["gizli"]]
    if yeni:
        kayit["liste"] += [dict(zip(("model", "metin"), k.split("\n", 1)), oto=True, zaman=time.time()) for k in yeni]
        write_prompts(kayit)
    # ses promptu birlesik tariflerin (" ; ") icinde de gecer; zincir ses denemeleri galeride ayri oge degil, parca tarifleri de sayilir
    ses_tarifler = collections.Counter(k.split("\n", 1)[1] for k, l in medya.items() for _ in l if k.startswith("ses\n"))
    ses_tarifler.update(s.strip() for p in ISLER.glob("*/*_ses*.zincir.json")
                        for s in json.loads(p.read_text(encoding="utf-8")).get("sesler", []) if s.strip())
    result = []
    for p in kayit["liste"]:
        m = medya.get(prompt_key(p["model"], p["metin"]), [])
        output = sum(n for s, n in ses_tarifler.items() if p["metin"] in s) if p["model"] == "ses" else len(m)
        result.append(dict(p, medya=m, cikti=output))
    return result


SENARYO_MD = Path(os.environ.get("STUDIO_SCENARIO_FILE") or pipeline_engine.KOK / "user" / "scenarios.md").expanduser()


async def list_scenarios_request(request):
    if not SENARYO_MD.exists():
        return error_response("Yerel senaryo dosyası bulunamadı.")
    return web.json_response({"md": SENARYO_MD.read_text(encoding="utf-8")})


async def list_prompts_request(request):
    return web.json_response(await asyncio.to_thread(promptlar))


async def prompt_request(req):
    """{model, metin} begenilenlere ekler; sil: true ile cikarir."""
    g = await req.json()
    model, text = g.get("model"), str(g.get("metin", "")).replace("​", "").strip()  # kopyalanan metinde gorunmez bosluk gelebiliyor
    if not text or model not in (*pipeline_engine.MODELLER, *pipeline_engine.DUZENLE_MODELLER, *pipeline_engine.KREA2EDIT, "ses"):
        return error_response("Prompt ya da model geçersiz.")
    kayit, anahtar = read_prompts(), prompt_key(model, text)
    kayit["liste"] = [p for p in kayit["liste"] if prompt_key(p["model"], p["metin"]) != anahtar]
    kayit["gizli"] = [k for k in kayit["gizli"] if k != anahtar]
    if g.get("sil"):
        kayit["gizli"].append(anahtar)
    else:
        kayit["liste"].append({"model": model, "metin": text, "oto": False, "zaman": time.time()})
    write_prompts(kayit)
    return web.json_response(await asyncio.to_thread(promptlar))


def remove_gallery_entry(p):
    if p.is_dir():
        shutil.rmtree(p)
    elif p.exists():
        p.unlink()


@legacy_parameters(ad="name")
def job_files(name):
    """Zincirin her seyi: is klasoru (promptlar, kareler, surumler), kapaklari, ComfyUI'a yuklenen baslangic kareleri,
    output'taki kare dokumleri, parca videolari ve ses parcalari. Kalici silme de cope tasima da bu listeyi kullanir."""
    return [ISLER / name, KAPAK / "is" / name, CIKTI / "zincir" / name,
            *(CIKTI / "video" / "zincir").glob(f"{name}*"), *(CIKTI / "zincir" / "ses").glob(f"{name}_*"), *(GIRDI / "zincir").glob(f"{name}*")]


@legacy_parameters(ad="name")
def job_was_removed(name):
    """Is klasoru yerinden kalkinca (silme ya da cop) durum baska ise gecer."""
    if durum["klasor"] == name:
        kalan = sorted(p.parent.name for p in ISLER.glob("*/is.json"))
        durum.update(klasor=kalan[-1] if kalan else None, hata=None, log=[])


@legacy_parameters(ad="name")
def delete_job(name):
    for p in job_files(name):
        remove_gallery_entry(p)
    delete_rating(f"is/{name}")
    job_was_removed(name)


DETAY_GIRDILER = ("unet_name", "ckpt_name", "clip_name", "vae_name", "lora_name", "seed", "noise_seed", "steps", "cfg",
                  "sampler_name", "scheduler", "denoise", "shift", "strength_model", "width", "height", "length", "megapixels")


@legacy_parameters(yol="path")
def effective_loras(path, secilen):
    """Ayrintidaki LoRA listesi: secilenler + PNG'ye gomulu workflow'da olup secilmemis olanlar ("oto": kodun ekledigi,
    or. Krea2 sansursuzde her iste realism_engine; kullanıcı 2026-11-25 ayrintida goremiyordu). Workflow okunamazsa secilenler kalir."""
    try:
        prompt = json.loads(Image.open(path).info["prompt"])
    except (OSError, KeyError, ValueError):
        return secilen
    var = {l.get("dosya") or f"{l.get('ad')}.safetensors" for l in secilen}
    extra = [{"dosya": Path(n["inputs"]["lora_name"]).name, "ad": Path(n["inputs"]["lora_name"]).stem,
           "guc": n["inputs"].get("strength_model", 1.0), "oto": True}
          for n in prompt.values() if isinstance(n, dict) and isinstance(n.get("inputs", {}).get("lora_name"), str)
          and Path(n["inputs"]["lora_name"]).name not in var]
    return secilen + extra


@legacy_parameters(yol="path")
def output_details(path):
    """Zincirin yazdigi detay; yoksa ComfyUI'in PNG'ye gomdugu workflow'dan modeller, promptlar ve ayarlar."""
    d = read_output_metadata(path)
    if d:
        d = dict(d)  # onbellekteki kopya degismesin
        if d.get("tur") == "duzenle" and path.suffix.lower() == ".png":
            d["loralar"] = effective_loras(path, d.get("loralar") or [])
        return d
    try:
        prompt = json.loads(Image.open(path).info["prompt"])
    except (OSError, KeyError, ValueError):
        return {"tur": "bilinmiyor"}
    dugumler = []
    for d in prompt.values():
        input_data = {k: v for k, v in d.get("inputs", {}).items() if k in DETAY_GIRDILER}
        text = [v for k, v in d.get("inputs", {}).items() if k in ("text", "prompt", "negative_prompt") and isinstance(v, str) and v.strip()]
        if input_data or text:
            dugumler.append({"dugum": d["class_type"], "ayarlar": input_data, "metin": text})
    return {"tur": "comfy", "dugumler": dugumler}


async def _parse_krea_loras(secilen):
    gecerli = {l["dosya"] for l in await asyncio.to_thread(list_image_loras)}
    return [(x["dosya"], min(3.0, max(-3.0, float(x["guc"])))) for x in secilen or [] if x.get("dosya") in gecerli]


@legacy_parameters(boyut="size", sahne="scene")
def _queue_krea_image(prompt, size, loralar, title, scene=None, mp=None):
    """Senaryodan Krea metinden-gorsel isi; sahne verilirse biten gorsel o sahnenin ornegi olur."""
    detay = {"tur": "duzenle", "model": "krea", "guc": None, "boyut": size, "tr": title, "en": prompt}
    yap = {"ad": "duzenle", "png": None, "ek": None, "prompt": prompt, "model": "krea", "guc": 0.6, "boyut": size, "poz": False, "detay": detay,
           "sahne": scene}
    if loralar:
        detay["loralar"] = [{"dosya": a, "ad": a.removesuffix(".safetensors"), "guc": gg} for a, gg in loralar]
    yap["loralar"] = loralar or None
    if mp is not None:
        detay["mp"] = yap["mp"] = mp
    enqueue_job("duzenle", title, yap, prompt, None, settings=detay)


def _parse_size(g):
    return g.get("boyut") if g.get("boyut") in pipeline_engine.BOYUTLAR else "9:16"


def _scene_megapixels(g):
    if g.get("mp") is None:
        return None
    mp = float(g["mp"])
    if not 0.25 <= mp <= 16:
        raise ValueError("Çözünürlük geçersiz.")
    return mp


async def preview_scene(req):
    """{sahneler: [{no, prompt, boyut?}]}: her biri Krea ile metinden cizilir (boyut md notundan, yoksa dikey), biten gorsel
    sahnenin ornegi olur. Var olan gorsel ezilmez."""
    g = await req.json()
    items = g.get("sahneler") or []
    if not isinstance(items, list) or not items or len(items) > 200:
        return error_response("Sahne listesi geçersiz.", 400)
    try:
        loras = await _parse_krea_loras(g.get("loralar"))
    except (ValueError, TypeError, KeyError):
        return error_response("LoRA seçimi geçersiz.", 400)
    try:
        mp = _scene_megapixels(g)
    except (TypeError, ValueError):
        return error_response("Çözünürlük geçersiz.", 400)
    eklenen = 0
    for s in items:
        no, prompt = str(s.get("no", "")), str(s.get("prompt", "")).strip()
        if not SAHNE_NO.fullmatch(no) or not prompt or len(prompt) > 4000 or (SAHNE_GORSEL / f"{no}.jpg").exists() and not g.get("ez"):
            continue
        _queue_krea_image(prompt, _parse_size(s), loras, f"Önizleme · sahne {no}", sahne=no, mp=mp)
        eklenen += 1
    return web.json_response({"ok": True, "adet": eklenen})


async def queue_scene(req):
    """{prompt, boyut, baslik, loralar}: senaryonun Krea blogu Yeni'ye gitmeden dogrudan kuyruga (Krea metinden, istekteki oranla)."""
    g = await req.json()
    prompt = str(g.get("prompt", "")).strip()
    if not prompt or len(prompt) > 4000:
        return error_response("Prompt geçersiz.", 400)
    try:
        loras = await _parse_krea_loras(g.get("loralar"))
    except (ValueError, TypeError, KeyError):
        return error_response("LoRA seçimi geçersiz.", 400)
    try:
        mp = _scene_megapixels(g)
    except (TypeError, ValueError):
        return error_response("Çözünürlük geçersiz.", 400)
    _queue_krea_image(prompt, _parse_size(g), loras, str(g.get("baslik") or "Senaryo")[:80], mp=mp)
    return web.json_response({"ok": True})


async def list_scene_images(request):
    SAHNE_GORSEL.mkdir(parents=True, exist_ok=True)
    return web.json_response({p.stem: int(p.stat().st_mtime) for p in SAHNE_GORSEL.glob("*.jpg")})


async def list_scene_ratings(request):
    """{sahne: {yol, puan}}: onizlemesi output'tan gelen sahnelerin galerideki begenisi (1 / -1 / 0)."""
    puanlar = read_ratings()
    return web.json_response({no: {"yol": y, "puan": puanlar.get(f"cikti/{y}", 0)} for no, y in scene_sources().items()
                              if (SAHNE_GORSEL / f"{no}.jpg").is_file()})


async def scene_image_path(req):
    no = req.match_info["no"]
    p = SAHNE_GORSEL / f"{no}.jpg"
    if not SAHNE_NO.fullmatch(no) or not p.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(p, headers={"Cache-Control": "no-cache"})


async def serve_scene_image(req):
    """multipart: no + dosya (yukleme) | no + son=1 (en son uretilen duzenleme gorseli) | no + sil=1."""
    form = await req.post()
    no = str(form.get("no", ""))
    if not SAHNE_NO.fullmatch(no):
        return error_response("Geçersiz sahne.", 400)
    if form.get("sil") == "1":
        (SAHNE_GORSEL / f"{no}.jpg").unlink(missing_ok=True)
        save_scene_source(no)
        return web.json_response({"ok": True})
    try:
        if form.get("son") == "1":
            adaylar = sorted((CIKTI / "duzenle").glob("*.png"), key=lambda x: x.stat().st_mtime, reverse=True)
            if not adaylar:
                return error_response("Henüz üretilmiş görsel yok.", 404)
            await asyncio.to_thread(save_scene_image, no, adaylar[0])
        elif isinstance(form.get("dosya"), web.FileField):
            await asyncio.to_thread(save_scene_image, no, form["dosya"].file)
        else:
            return error_response("Görsel gerekli.", 400)
    except OSError:
        return error_response("Görsel açılamadı.", 400)
    return web.json_response({"ok": True})


GIRDI_AD = re.compile(r"duzenle_\d{8}-\d{6}(?:_ek2?)?\.png")


@legacy_parameters(yol="path")
def edit_inputs(path):
    """Gorsel duzenleme ciktisinin girdi gorselleri: input/zincir/duzenle_<tarih>[_ek|_ek2].png (cikti_sil ayni adla siliyor)."""
    if path.parent != CIKTI / "duzenle":
        return []
    ts = path.stem.split("_")[0]
    return [n for n in (f"duzenle_{ts}.png", f"duzenle_{ts}_ek.png", f"duzenle_{ts}_ek2.png") if reference_library.resolve_reference(n)]


async def input_file(req):
    name = req.match_info["ad"]
    p = reference_library.resolve_reference(name) if GIRDI_AD.fullmatch(name) else None
    if not p:
        raise web.HTTPNotFound()
    return web.FileResponse(p, headers={"Cache-Control": "no-cache"})


async def edit_again_request(req):
    """Bitmis gorsel duzenlemeyi yeniden siraya koyar. Varsayilan: ayni girdi, prompt ve model, her biri kendi rastgele seed'iyle.
    "Tekrarla" menusu (multipart ya da JSON): seed "ayni" -> kayitli seed (tek kare); prompt -> yeni Ingilizce prompt; gorsel dosyasi -> yeni 1. girdi."""
    yeni_png = None
    if req.content_type.startswith("multipart/"):
        form = await req.post()
        g = {k: form[k] for k in ("yol", "adet", "seed", "prompt", "baslik") if k in form}
        if isinstance(form.get("gorsel"), web.FileField):
            try:
                c_ = io.BytesIO()
                ImageOps.exif_transpose(Image.open(form["gorsel"].file)).convert("RGB").save(c_, "PNG")
            except OSError:
                return error_response("Görsel açılamadı (HEIC ise JPG/PNG olarak seç).")
            yeni_png = c_.getvalue()
    else:
        g = await req.json()
    path = resolve_output_path(g.get("yol", ""))
    if not path or path.parent != CIKTI / "duzenle":
        return error_response("Bu çıktı yeniden kuyruğa eklenemez.", 404)
    d = await asyncio.to_thread(output_details, path)
    model, prompt = d.get("model"), d.get("en")
    yeni_prompt = str(g.get("prompt") or "").strip()
    if yeni_prompt:
        prompt = yeni_prompt
    if d.get("tur") not in ("duzenle", "poz") or prompt is None or not model:  # "" = bos prompt cizimi (2026-11-30)
        return error_response("Bu çıktının kaydı eksik (eski ya da dışarıdan gelen dosya).", 409)
    if model not in pipeline_engine.DUZENLE_MODELLER and model not in pipeline_engine.KREA2EDIT:
        return error_response("Model artık yok.", 409)
    ts = path.stem.split("_")[0]
    oku = lambda ek: (p.read_bytes() if (p := reference_library.resolve_reference(f"duzenle_{ts}{ek}.png")) else None)
    png, ek, ek2 = oku(""), oku("_ek"), oku("_ek2")
    if yeni_png is not None:
        if png is None and model not in pipeline_engine.KREA2EDIT:
            return error_response("Bu görsel metinden çizildi; başlangıç görseli yok.", 409)
        png = yeni_png
    if model in pipeline_engine.KREA2EDIT and png is None:
        return error_response("Girdi görseli diskte yok (silinmiş); tekrar kuyruğa eklenemez.", 409)
    try:
        count = min(6, max(1, int(g.get("adet", 1))))
    except (TypeError, ValueError):
        count = 1
    seed = None
    if g.get("seed") == "ayni":
        if d.get("seed") is None:
            return error_response("Bu görselin seed'i kayıtlı değil (eski çıktı); rastgele seç.", 409)
        seed, count = int(d["seed"]), 1  # ayni seed'le birden fazla kare ayni sonucu verir
    poz = d.get("tur") == "poz"
    size = d.get("boyut") or ("kaynak" if model in pipeline_engine.KREA2EDIT else "16:9")
    detay = {k: v for k, v in d.items() if k not in ("sure_sn", "seed")}
    title = str(g.get("baslik") or "").strip()[:70]  # istege bagli: yeni promptun adi
    if yeni_prompt:
        detay.update(en=yeni_prompt, tr=title)
    png_ad, ek_ad, ek2_ad = queue_image(png), queue_image(ek, "_ek"), queue_image(ek2, "_ek2")
    grup = str(time.time_ns()) if count > 1 else None
    for n in range(1, count + 1):
        yap = {"ad": "duzenle", "png": png_ad, "ek": ek_ad, "prompt": prompt, "model": model, "guc": d.get("guc") or 0.6, "boyut": size, "poz": poz,
               "detay": dict(detay), "grup": grup,
               "loralar": [(x["dosya"], x["guc"]) for x in d.get("loralar", [])] or None, "seed": seed}
        if ek2_ad:
            yap["ek2"] = ek2_ad
        name = title or (prompt_title(prompt) if yeni_prompt else d.get("tr") or prompt)  # yeni promptta eski baslik yaniltir
        enqueue_job("duzenle", f"Tekrar{f' ({n}/{count})' if count > 1 else ''} · {name}", yap, prompt, queue_cover(png) if png else None, settings=dict(detay))
    return web.json_response({"ok": True, "adet": count})


async def details_request(req):
    q = req.query
    if "referans_id" in q:
        path = reference_library.valid_reference_path(q["referans_id"])
        if not path:
            return error_response("Referans görsel bulunamadı.", 404)
        return web.json_response({"dosya_yolu": str(path), "bayt": path.stat().st_size})
    if "is_" in q:
        name = q["is_"]
        if not IS_ADI.fullmatch(name) or not (ISLER / name / "is.json").exists():
            return error_response("İş bulunamadı.", 404)
        setting = json.loads((ISLER / name / "is.json").read_text(encoding="utf-8"))
        if "oran" in setting:
            setting["oran"] = pipeline_engine.legacy_saved_ratio(setting["oran"])
        return web.json_response(dict(setting, tur="zincir"))
    path = resolve_output_path(q.get("yol", ""))
    if not path:
        return error_response("Dosya bulunamadı.", 404)
    d = await asyncio.to_thread(output_details, path)
    if d.get("tur") == "duzenle" and d.get("seed") is not None:
        d["seed_metin"] = str(d["seed"])
    girdiler = edit_inputs(path)
    return web.json_response(dict(d, girdiler=girdiler) if girdiler else d)


@legacy_parameters(yol="path")
def output_files(path):
    """Ciktiyla giden her sey: ayni adli yan dosyalar (.zincir.json, .txt...), kapak, sesinin parcalari, panoramanin VR turevleri
    ve duzenlemenin yuklenen girdisi. (dosyalar, kutuphane alias adi ya da None) doner; kalici silme de cop de bunu kullanir."""
    ad = glob.escape(path.stem)
    files = [*path.parent.glob(ad + ".*"), *(CIKTI / "zincir" / "ses").glob(ad + "_p*"), KAPAK / "cikti" / f"{path.relative_to(CIKTI)}.jpg"]
    if path.parent == PANO:  # VR turevleri galeride gorunmuyor, panoramayla gider
        files += [x for t in PANO_TUREV for x in PANO.glob(ad + t + ".*")]
    alias = None
    if path.parent == CIKTI / "duzenle":  # duzenle/<tarih>_00001_.png <- input/zincir/duzenle_<tarih>.png
        alias = f"duzenle_{path.stem.split('_')[0]}.png"
        files.append(GIRDI / "zincir" / alias)
    return files, alias


@legacy_parameters(yol="path")
def delete_output(path):
    files, alias = output_files(path)
    for p in files:
        remove_gallery_entry(p)
    delete_rating(f"cikti/{path.relative_to(CIKTI).as_posix()}")
    if alias:
        reference_library.remove_alias(alias)  # kutuphane dosyasi baska islerle paylasilir, silinmez


# ---------- begenilmeyen ciktilari kendiliginden silme (kullanıcı, 2026-11-25) ----------
# Galerideki her uretim (gorsel, video, zincir) 1 gun icinde begenilmezse (puan 1 degilse) dosyalariyla kalici silinir.
# Yuklenen gorseller (output/yukle) ve panoramalar uretim degil, dokunulmaz; calisan ya da siradaki zincir silinmez.
# Ozellik acildigi anda var olan ciktilarin 1 gunu o andan baslar (OTO_SIL kaydi), hepsi birden aniden gitmesin.
OTO_SIL_SN = 24 * 3600
OTO_SIL = pipeline_engine.KOK / "user" / "zincir_oto_sil.json"


def auto_delete():
    from server.audio_gallery import audio_items, audio_path
    from media.trash import trash_output

    if not OTO_SIL.exists():
        OTO_SIL.write_text(json.dumps({"bas": time.time()}), encoding="utf-8")
    setting = json.loads(OTO_SIL.read_text(encoding="utf-8"))
    start = setting["bas"]
    if "ses_bas" not in setting:
        setting["ses_bas"] = time.time()
        OTO_SIL.write_text(json.dumps(setting), encoding="utf-8")
    korunan = {x.get("is_") for x in runtime_state.sira} | {durum["klasor"] if durum["calisiyor"] else None}
    if runtime_state.calisan:
        korunan.add(runtime_state.calisan.get("is_"))
    simdi, silinen = time.time(), 0
    for o in gallery_items():
        if o.get("referans_id"):
            continue
        if o["puan"] in (1, 2) or o.get("pano") or simdi - max(o["zaman"], start) < OTO_SIL_SN:
            continue
        try:
            if "is_" in o:
                if o["is_"] in korunan:
                    continue
                delete_job(o["is_"])
            else:
                path = resolve_output_path(o["yol"])
                if not path or path.parent == CIKTI / "yukle":
                    continue
                delete_output(path)
            silinen += 1
        except OSError as e:  # acik dosya (oynatiliyor olabilir): sonraki turda yeniden denenir
            print("Oto silme atlandi:", o.get("is_") or o.get("yol"), e)
    tusa = 0
    for audio in audio_items():
        if audio["score"] in (1, 2) or simdi - max(audio["time"], setting["ses_bas"]) < OTO_SIL_SN:
            continue
        try:
            path = audio_path(audio["path"])
            if path.is_relative_to(CIKTI / "yukle") or (read_output_metadata(path) or {}).get("tur") not in ("muzik", "ses"):
                continue
            trash_output(path)
            tusa += 1
        except (OSError, web.HTTPNotFound) as e:
            print("Oto ses taşıma atlandı:", audio["path"], e)
    if silinen:
        print(f"Begenilmeyen {silinen} cikti silindi (1 gunden eski).")
    if tusa:
        print(f"{tusa} beğenilmeyen ses çöpe taşındı (1 günden eski).")
    # kutuphane gorselleri de ayni surede: 1 gun kullanilmayan (kullanıcı, 2026-11-25)
    if n := pipeline_engine.delete_legacy_library_entry(OTO_SIL_SN, start):
        print(f"Kutuphaneden 1 gundur kullanilmayan {n} gorsel silindi.")


async def auto_delete_loop(_app):
    while True:
        try:
            await asyncio.to_thread(auto_delete)
        except Exception as e:
            print("Oto silme hatasi:", e)
        await asyncio.sleep(3600)


@legacy_parameters(kaynak="source", hedef="target")
async def serve_cover(source, target):
    """320 px JPG; kaynak degismedikce bir kere uretilir. Video icin ilk saniyeden bir kare."""
    if not target.exists() or target.stat().st_mtime < source.stat().st_mtime:
        target.parent.mkdir(parents=True, exist_ok=True)
        video = source.suffix.lower() in (".mp4", ".webm")
        async with kapak_sirasi:
            if source.suffix.lower() in audio_covers.FORMATS | {".wav"}:
                artwork = await asyncio.to_thread(audio_covers.read_art, source)
                if not artwork:
                    raise web.HTTPNotFound()
                target.write_bytes(await asyncio.to_thread(audio_covers.jpeg_art, artwork))
            else:
                await asyncio.to_thread(subprocess.run, [
                    "ffmpeg", "-y", "-loglevel", "error", *(["-ss", "0.1"] if video else []), "-i", str(source),
                    "-frames:v", "1", "-vf", "scale=320:-2", "-q:v", "5", str(target)], check=False)
    if not target.exists():
        raise web.HTTPNotFound()
    # no-cache: tarayici her seferinde sorar, degismediyse 304 doner; kapak yenilenince eskisi kalmaz
    return web.FileResponse(target, headers={"Cache-Control": "no-cache"})


async def output_cover(req):
    path = resolve_output_path(req.match_info["yol"])
    if not path:
        raise web.HTTPNotFound()
    return await serve_cover(path, KAPAK / "cikti" / f"{path.relative_to(CIKTI)}.jpg")


async def output_last_frame(req):
    """Cikti videosunun son karesi (PNG); son kareden yeni zincir icin."""
    path = resolve_output_path(req.match_info["yol"])
    if not path or path.suffix.lower() not in (".mp4", ".webm"):
        raise web.HTTPNotFound()
    target = KAPAK / "sonkare" / f"{path.relative_to(CIKTI)}.png"
    if not target.exists() or target.stat().st_mtime < path.stat().st_mtime:
        target.parent.mkdir(parents=True, exist_ok=True)
        # son 1 sn'yi cozer, -update 1 her kareyi ayni dosyaya yazar: geriye son kare kalir
        await asyncio.to_thread(subprocess.run, ["ffmpeg", "-y", "-loglevel", "error", "-sseof", "-1", "-i", str(path), "-update", "1", str(target)], check=False)
    if not target.exists():
        raise web.HTTPNotFound()
    return web.FileResponse(target)


# LoRA kartlarinin gorseli (2026-12-10, A1111 tarzi kartlar): once models/loras'ta <ad>.preview.png gibi dosya (A1111 kurali),
# yoksa o LoRA'yla yapilmis en yuksek puanli cikti (esitse en yenisi). Kullanim sayisi ve son kullanim siralama icindir.
LORA_ONIZLEME_UZANTI = (".preview.png", ".preview.jpg", ".preview.jpeg", ".preview.webp", ".png", ".jpg", ".jpeg", ".webp")


@legacy_parameters(ad="name")
def lora_preview_file(name):
    dosya = lora_files().get(f"{name}.safetensors")
    if dosya:
        return next((p for u in LORA_ONIZLEME_UZANTI if (p := dosya.with_suffix(u)).is_file()), None)


def lora_covers():
    """{lora adi: {kapak, kaynak: "dosya"|"cikti", sayi, son}}; yalniz gorsel LoRA listesindekiler."""
    names = {l["ad"] for l in list_image_loras()}
    result = {}
    for o in gallery_items():  # yeniden eskiye
        if o.get("video") or "yol" not in o:
            continue
        d = read_output_metadata(CIKTI / o["yol"]) or {}
        loras = d.get("loralar") or []
        oncelik = (o["puan"], -len(loras))  # yuksek puan, sonra az LoRA'li (kartlar ayni kapagi paylasmasin), sonra yeni
        for l in loras:
            name = l.get("ad") or str(l.get("dosya", "")).removesuffix(".safetensors")
            if name not in names:
                continue
            k = result.setdefault(name, {"sayi": 0, "son": o["zaman"], "yol": o["yol"], "oncelik": oncelik})
            k["sayi"] += 1
            if oncelik > k["oncelik"]:
                k.update(yol=o["yol"], oncelik=oncelik)
    cikti_ = {}
    for name in names:
        k = result.get(name, {})
        dosya_ = lora_preview_file(name)
        if dosya_:
            kapak = f"/kapak/lora/{quote(name)}?v={int(dosya_.stat().st_mtime)}"
        elif k:
            kapak = f"/kapak/cikti/{quote(k['yol'])}"
        else:
            kapak = None
        cikti_[name] = {"kapak": kapak, "kaynak": "dosya" if dosya_ else "cikti" if k else None,
                      "sayi": k.get("sayi", 0), "son": k.get("son")}
    return cikti_


async def list_lora_covers(request):
    return web.json_response(await asyncio.to_thread(lora_covers))


async def lora_cover(req):
    name = req.match_info["ad"]
    if name not in {l["ad"] for l in await asyncio.to_thread(list_image_loras)}:
        raise web.HTTPNotFound()
    source = lora_preview_file(name)
    if not source:
        raise web.HTTPNotFound()
    return await serve_cover(source, KAPAK / "lora" / f"{name}.jpg")


async def job_cover(req):
    name, file_name = req.match_info["is"], req.match_info["dosya"]
    if not IS_ADI.fullmatch(name) or not re.fullmatch(rf"({name}[^/\\]*\.mp4|baslangic\.png|anahtar_\d\d\.png)", file_name) or not (ISLER / name / file_name).is_file():
        raise web.HTTPNotFound()
    return await serve_cover(ISLER / name / file_name, KAPAK / "is" / name / f"{file_name}.jpg")


@legacy_parameters(yol="path")
async def optimize_mp4_start(path):
    """ComfyUI ciktisinda moov atom'u dosya sonunda: telefon tarayicisi oynatmaya baslamadan once sona gidip geri doner (yavas acilir).
    Basa alinmis kopya KAPAK/faststart altinda tutulur (orijinal degismez); moov zaten basta ise orijinal doner."""
    try:
        size = path.stat().st_size
        with open(path, "rb") as f:
            pos = 0
            while pos < size:
                f.seek(pos)
                h = f.read(8)
                if len(h) < 8:
                    break
                sz, tp = _struct.unpack(">I4s", h)
                if tp == b"moov":
                    return path
                if tp == b"mdat":  # moov mdat'ten sonra: basa almak gerek
                    break
                if sz == 1:
                    sz = _struct.unpack(">Q", f.read(8))[0]
                if sz < 8:
                    return path
                pos += sz
    except OSError:
        return path
    key = hashlib.sha1(f"{path}|{path.stat().st_mtime_ns}".encode()).hexdigest()[:20]
    target = KAPAK / "faststart" / f"{key}.mp4"
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        gecici = target.with_suffix(".tmp.mp4")
        r = await asyncio.to_thread(subprocess.run, ["ffmpeg", "-y", "-loglevel", "error", "-i", str(path), "-c", "copy", "-movflags", "+faststart", str(gecici)], capture_output=True)
        if r.returncode or not gecici.exists():
            return path
        gecici.replace(target)
    return target


async def serve_output(req):
    path = (CIKTI / req.match_info["yol"]).resolve()
    if not path.is_relative_to(CIKTI) or path.suffix.lower() not in CIKTI_UZANTI or not path.is_file():
        raise web.HTTPNotFound()
    if path.suffix.lower() == ".mp4":
        path = await optimize_mp4_start(path)
    return web.FileResponse(path)


async def watchdog_log_request(request):
    path = BEKCI / "watchdog.log"
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[-30:] if path.exists() else []
    return web.json_response(lines)


async def serve_file(req):
    name, file_name = req.match_info["is"], req.match_info["dosya"]
    if not IS_ADI.fullmatch(name):
        raise web.HTTPNotFound()
    klasor = ISLER / name
    path = None
    fps = job_fps(klasor) if (klasor / "is.json").exists() else pipeline_engine.FPS
    if file_name == "baslangic.png" or re.fullmatch(r"(?:anahtar_\d\d|h3_gorsel_[0-7])\.png", file_name) or re.fullmatch(rf"{name}(_\d+fps|_ses\d+)?(_2x)?\.mp4", file_name):
        path = klasor / file_name
    elif m := re.fullmatch(r"p(\d\d)\.png", file_name):  # parcanin son karesi
        kareler = sorted((klasor / f"p{m[1]}").glob("*.png"))
        path = kareler[-1] if kareler else None
    elif file_name == "son.png":  # zincirin son karesi, kayipsiz (son kareden yeni zincir icin)
        parts = sorted(p.parent for p in klasor.glob("p[0-9][0-9]/tamam"))
        kareler = sorted(parts[-1].glob("*.png")) if parts else []
        path = kareler[-1] if kareler else None
    elif (m := re.fullmatch(r"p(\d\d)\.mp4", file_name)) and (klasor / f"p{m[1]}" / "tamam").exists():
        path = klasor / file_name  # parcanin videosu, ilk istenince karelerinden yapilir
        if not path.exists():
            await asyncio.to_thread(subprocess.run, [
                "ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(klasor / f"p{m[1]}" / "%04d.png"),
                "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(path)], check=True)
    if not path or not path.exists():
        raise web.HTTPNotFound()
    if path.suffix.lower() == ".mp4":
        path = await optimize_mp4_start(path)
    return web.FileResponse(path)


VR_OYNATICI_PORT = 1304  # iw3-player; https, kendinden imzali sertifika


def is_port_open(ip, port):
    try:
        socket.create_connection((ip, port), timeout=1).close()
        return True
    except OSError:
        return False


async def vr_player_request(request):
    """VR modundaki "3D oynaticida ac": iw3-player belirli dosyayi adresle acamiyor, listesini acar."""
    ip = local_ip()
    return web.json_response({"url": f"https://{ip}:{VR_OYNATICI_PORT}/", "acik": await asyncio.to_thread(is_port_open, ip, VR_OYNATICI_PORT)})

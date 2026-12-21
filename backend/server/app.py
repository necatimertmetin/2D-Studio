"""Zincir Studio aiohttp uygulamasi ve ana API rotalari."""
from core.compatibility import legacy_parameters
import asyncio
import base64
import io
import json
import math
import random
import re
import shutil
import subprocess
import sys
import time
import zlib
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from aiohttp import web
from PIL import Image, ImageOps

from generation import engine as pipeline_engine
from generation import telemetry as uretim
from host_hardware import hardware_snapshot
from server import api_docs as api_belgeleri
from server import security as zincir_guvenlik
from studio_transport import studio_url
from server import music as studio_music
from server import audio_gallery
from server.studio_settings import check_settings, get_settings, pick_settings_path, put_settings, validate_settings_request
from server.v1_routes import register_v1_routes
from server.core_system import register_core_system_overview
from generation import h3 as h3_engine  # MiniMax H3 video modeli (2026-12-07)
from media import trash as trash_service  # cop kutusu: /api/sil cope tasir, geri yukleme ve kalici silme (2026-11-29)
from media import references as reference_library
from media import lineage
from generation import resume as segment_recovery  # bir parcadan itibaren yeniden cekim (2026-12-01)
from jobs import batch_plan
from jobs import estimates as queue_estimates  # sira kartinda is basi ve toplam tahmini sure (2026-12-02)
from lora import training as training_service  # LoRA egitimi (Krea2, musubi); route'lar main()'de kur() ile
from core import state as runtime_state
from core.krea_timing import estimate_tokens
from media import video_api as video_routes
from twod import api as twod_api
from twod.task_tools import inventory as twod_inventory
from twod.generation_requests import draft_tracking_requested, tracking_options
from generation.comfy import keyframe_path, fetch_comfy_queue, summarize_job
from media.gallery import (
    watchdog_log_request, details_request, list_lora_covers, lora_cover, edit_again_request, list_gallery_request, list_jobs_request, frame_request, prompt_request, list_prompts_request,
    rate_gallery_item, serve_scene_image, list_scene_images, queue_scene, preview_scene, list_scene_ratings, list_scenarios_request, vr_player_request,
    serve_output, serve_file, input_file, delete_job, output_cover, job_cover, auto_delete_loop, scene_image_path, output_last_frame, video_info,
)
from lora.civitai import fetch_lora_previews
from lora.catalog import (
    list_image_loras_request, open_lora_folder, update_lora_notes, list_loras_request, list_image_loras, list_loras, lora_notes,
)
from core.state import (
    BEKCI, CIKTI, DUZEN_SERI, IS_ADI, ISLER, KAPAK, OTURUM_BOSTA_SN, PORT, SIRA_GIRDI, baslayanlar,
    close_translator, resolve_output_path, write_output_metadata, durum, relative_output_path, error_response, resolve_source_video, oturum, sira, yan, local_ip,
)
from llm.api import (
    translate_prompt_request, create_reference_prompt, generate_from_reference, translate_images_request, handle_model_selection, split_story_request, handle_model_session, close_orphaned_qwen,
)
from jobs.queue import (
    SIRA_ISLERI, stop_when_idle, job_queue_info, cover_url, listen_for_previews, prompt_title, queue_image, get_queued_job, queue_cover,
    save_queue, load_queue, run_queue, enqueue_job, queue_options, read_tracking, write_tracking, is_tracking,
)
from server.system import (
    stop_comfy_request, restart_comfy_request, restart_all_request, restart_server_request, shutdown_request, show_in_folder_request,
    upload_library_reference, segment_request, list_segments_request, prepare_pc_restart_request, cancel_pc_restart_request, restart_pc_request, profile_request,
    list_profiles_request, library_file, library_thumbnail_file,
)

sys.path.insert(0, str(pipeline_engine.PROJE / "comfy_nodes" / "prompt_translation"))
from translator import cache_translation  # noqa: E402


async def lineage_request(req):
    return web.json_response(await asyncio.to_thread(lineage.asset_lineage, req.query.get("key", "")))


# ---------- sayfa ----------


async def api_h3_specs(request):
    """Specs sekmesi: H3 parca olcumleri (user/h3_specs.jsonl)."""
    return web.json_response(await asyncio.to_thread(h3_engine.specler))


def generation_measurements():
    models = {model: "video" if config["kind"] == "video" else "gorsel"
              for model, config in twod_inventory()["models"].items() if model != "h3"}
    models.update({model: "ses" for model, filename in pipeline_engine.MMAUDIO_MODELLER.items()
                   if (pipeline_engine.KOK / "models" / "mmaudio" / filename).is_file()})
    from jobs import calibration
    return {"models": models, "rows": queue_estimates.generation_measurements(), "calibration": calibration.accuracy()}


async def generation_measurements_request(request):
    return web.json_response(await asyncio.to_thread(generation_measurements))

async def h3_settings_request(request):
    """H3 varsayilan ayarlari."""
    return web.json_response(h3_engine.available_options())


async def automatic_loras_request(req):
    onceki = pipeline_engine.automatic_krea_lora_settings()
    if req.method == "GET":
        return web.json_response(onceki)
    try:
        items = await req.json()
    except ValueError:
        return error_response("Geçersiz LoRA listesi.", 400)
    if not isinstance(items, list):
        return error_response("Geçersiz LoRA listesi.", 400)
    izinli = {l["dosya"] for l in list_image_loras()} | {l["dosya"] for l in onceki}
    settings = {}
    for l in items:
        if not isinstance(l, dict):
            return error_response("Geçersiz LoRA kaydı.", 400)
        name, strength, aktif = l.get("dosya"), l.get("guc"), l.get("aktif")
        if (not isinstance(name, str) or name not in izinli or name in settings
                or type(strength) not in (int, float) or not -math.inf < strength < math.inf or not isinstance(aktif, bool)):
            return error_response("LoRA adı, gücü veya açık/kapalı ayarı geçersiz.", 400)
        settings[name] = {"dosya": name, "guc": strength, "aktif": aktif}
    result = list(settings.values())
    pipeline_engine.write_json(pipeline_engine.KREA_OTOMATIK_LORA_DOSYASI, result)
    return web.json_response(result)


async def preview_request(request):
    if not runtime_state.son_onizleme:
        raise web.HTTPNotFound()
    return web.Response(body=runtime_state.son_onizleme, content_type="image/jpeg", headers={"Cache-Control": "no-store"})


MANIFEST = {"name": "2D Studio", "short_name": "2D Studio", "start_url": "/", "display": "standalone",
            "background_color": "#101317", "theme_color": "#101317",
            "icons": [{"src": f"/ikon/ikon-{n}.png", "sizes": f"{n}x{n}", "type": "image/png", "purpose": "any maskable"} for n in (192, 512)]}


async def manifest(request):
    return web.json_response(MANIFEST, content_type="application/manifest+json")


FRONTEND = pipeline_engine.PROJE / "frontend"
STUDIO = FRONTEND / "dist"  # yeni arayuz (React/Vite build)
# Eski /v2 adresleri koke yonlenir.
# Bu on ekler Studio'nun tek sayfa yedeginden cikar: sunucunun kendi yollari, bilinmeyeni 404 olsun
STUDIO_DISI = ("api/", "dosya/", "cikti/", "kapak/", "ikon/", "ui/", "ornek/", "cop/", "girdi/", "sonkare/", "kutuphane/",
               "sahne/", "eski")


async def redirect_to_studio(req):
    raise web.HTTPFound("/" + req.match_info.get("yol", ""))


async def legacy_icon(request):
    parts = request.match_info["path"].split("/")
    aliases = {"yeni": "new", "onizleme.html": "preview.html", "zincir.ico": "studio.ico"}
    parts = [aliases.get(part, "icon-" + part[5:] if part.startswith("ikon-") else part) for part in parts]
    root = (FRONTEND / "static" / "icons").resolve()
    path = root.joinpath(*parts).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(path)


async def studio(req):
    """Kok: yeni arayuzun build ciktisi; dosya yoksa index.html (tek sayfa). Klasor disina cikilamaz."""
    ic = req.match_info.get("yol", "")
    if ic.startswith(STUDIO_DISI):
        raise web.HTTPNotFound()
    path = (STUDIO / ic).resolve()
    if not path.is_relative_to(STUDIO.resolve()):
        raise web.HTTPNotFound()
    if not path.is_file():
        if ic.startswith("assets/"):
            raise web.HTTPNotFound()
        path = STUDIO / "index.html"
        if not path.is_file():
            raise web.HTTPNotFound(text="Yeni arayüz derlenmemiş: frontend içinde npm run build")
    onbellek = "public, max-age=31536000, immutable" if "assets" in path.parts else "no-cache"
    return web.FileResponse(path, headers={"Cache-Control": onbellek})


# ---------- zincir / is baslatma ----------


async def start_request(req):
    tracking = tracking_options(req)
    if tracking and (is_tracking(tracking['takip']) or read_tracking(tracking['takip'])):
        return web.json_response({'ok': True})
    return await enqueue_video(await req.post(), tracking, draft_tracking=draft_tracking_requested(req))


@legacy_parameters(takip="tracking", hedef="target")
async def enqueue_video(form, tracking, *, target=None, draft_tracking=False):
    ayar = json.loads(form["is"])
    duration = float(ayar["parca_sn"])
    if not math.isfinite(duration) or duration <= 0:
        return error_response("Parca suresi pozitif ve sonlu olmali.")
    durations = [duration] * int(ayar["parca_sayisi"])
    parts = [{"tr": p["tr"].strip(), "en": p["en"].strip()} for p in ayar["parcalar"]]
    if len(parts) != len(durations):
        return error_response(f"{len(durations)} parça bekleniyordu, {len(parts)} geldi.")
    if not parts[0]["en"]:
        return error_response("İlk parçanın promptu boş olamaz.")
    model = ayar.get("model", "wan")
    if model not in pipeline_engine.MODELLER:
        return error_response(f"Bilinmeyen model: {model}")
    mp = float(ayar.get("mp", 0.38))
    if not math.isfinite(mp) or mp <= 0 or (model != "h3" and not 0.05 <= mp <= 1):
        return error_response(f"Gecersiz goruntu boyutu: {mp}")
    if model == "h3":
        if isinstance(h3a := ayar.get("h3_ayar"), dict):
            try:
                h3_engine.select_unet(h3a)
            except ValueError as exc:
                return error_response(str(exc))
        ayar["svi"], ayar["loralar"], ayar["anahtar"], ayar["bitisler"] = False, [], None, []
    for i in range(1, len(parts)):
        if not parts[i]["en"]:  # bos parca oncekiyle ayni devam eder
            parts[i] = dict(parts[i - 1])
    # anahtar kare: parca basina bitis pozu (Ingilizce), model k2e turu; baslangic gorseli sart (kareler ondan cizilir)
    key = ayar.get("anahtar") or None
    if key:
        if key.get("model") not in pipeline_engine.ANAHTAR_MODELLER:
            return error_response(f"Anahtar kare modeli bilinmiyor: {key.get('model')}")
        if not isinstance(form.get("gorsel"), web.FileField):
            return error_response("Anahtar kare için başlangıç görseli gerekli (kareler ondan çizilir).")
        key = {"model": key["model"], "onay": bool(key.get("onay", True))}
        bitisler = [str(b or "").strip()[:600] for b in ayar.get("bitisler") or []]
        for i, p in enumerate(parts):
            p["bitis"] = bitisler[i] if i < len(bitisler) else ""
    var = {l["high"] for l in await asyncio.to_thread(list_loras)}
    loralar = [{"ad": str(x["ad"]), "high": x.get("high"), "low": x.get("low"), "guc": float(x["guc"])} for x in ayar.get("loralar") or []]
    for x in loralar:
        if any(d and d not in var for d in (x["high"], x["low"])):
            return error_response(f"LoRA bulunamadı: {x['ad']} (Yenile'ye bas).")
    sabit = ayar.get("sabit", "").strip()
    # secili LoRA'larin tetikleyici kelimeleri tarifte yoksa eklenir
    notlar = lora_notes()
    tetikler = [t for x in loralar if (t := notlar.get(x["ad"], {}).get("tetik")) and t.lower() not in sabit.lower()]
    # kisi tetigi egitimdeki gibi basa "Video of <tetik>." olarak, digerleri sona eklenir
    kisi = [t for t in dict.fromkeys(tetikler) if re.search(r"\b(woman|man)$", t, re.I)]
    sabit = " ".join([*(f"Video of {t}." for t in kisi), ", ".join(x for x in (sabit, *(t for t in tetikler if t not in kisi)) if x)]).strip()
    seed = int(ayar["seed"]) if ayar.get("seed") not in (None, "") else random.randint(0, 2**48)
    oran = ayar.get("oran", "16:9")
    if oran not in pipeline_engine.BOYUTLAR:
        return error_response("Bilinmeyen oran.")
    svi = bool(ayar.get("svi", True))  # SVI devam (2026-11-17); eski arayuzden gelen istekte de acik
    devam_is = str(ayar.get("devam_is") or "")  # "son kareden zincir": SVI bu isin son latent'inden devam eder
    if devam_is and not (IS_ADI.fullmatch(devam_is) and (ISLER / devam_is).is_dir()):
        devam_is = ""
    image, bitis = form.get("gorsel"), form.get("bitis")
    h3_gorseller = ayar.get("h3_gorseller", [])
    if not isinstance(h3_gorseller, list) or len(h3_gorseller) > 8:
        return error_response("En fazla 8 ek görsel ekleyebilirsin.")
    ekler = []
    if h3_gorseller and (model != "h3" or not isinstance(image, web.FileField)):
        return error_response("Ek görseller için H3 ve bir başlangıç karesi gerekli.")
    for i, ek in enumerate(h3_gorseller):
        alan = form.get(f"h3_gorsel_{i}")
        if not isinstance(ek, dict) or not isinstance(alan, web.FileField):
            return error_response("Ek görsel eksik.")
        rol, sn = ek.get("rol"), ek.get("sn")
        if rol not in ("referans", "kare", "son"):
            return error_response("Ek görselin kullanımı geçersiz.")
        if rol == "kare" and (not isinstance(sn, (int, float)) or not 0 < sn < duration):
            return error_response("Kare zamanı ilk parçanın başı ile sonu arasında olmalı.")
        ekler.append((alan, f"h3_gorsel_{i}.png", {"rol": rol, **({"sn": sn} if rol == "kare" else {})}))
    if model == "h3" and isinstance(bitis, web.FileField) and any(ek["rol"] == "son" for _, _, ek in ekler):
        return error_response("H3 icin tek bir bitis karesi sec.")
    if model == "h3" and sum(ek["rol"] == "son" for _, _, ek in ekler) > 1:
        return error_response("H3 icin tek bir bitis karesi sec.")
    previous = next((x for x in sira if x["id"] == ayar.get("yerine")), None) if ayar.get("yerine") else None
    if ayar.get("yerine") and not previous:
        return error_response("Düzenlenen iş sırada yok (başlamış ya da silinmiş olabilir).", 409)

    while (klasor := ISLER / datetime.now().strftime("%Y%m%d-%H%M%S")).exists():  # ayni saniyede ikinci is: klasor adi saniyeden
        await asyncio.sleep(0.2)
    klasor.mkdir(parents=True)
    for alan, ad in [(image, "baslangic.png"), (bitis, "bitis.png"), *((alan, ad) for alan, ad, _ in ekler)]:
        if isinstance(alan, web.FileField):
            try:  # telefon fotograflari EXIF'le donuk gelir
                ImageOps.exif_transpose(Image.open(alan.file)).convert("RGB").save(klasor / ad)
            except OSError:
                shutil.rmtree(klasor)
                return error_response("Görsel açılamadı (HEIC ise JPG/PNG olarak seç).")
            await asyncio.to_thread(lambda: reference_library.add_reference((klasor / ad).read_bytes(), "", "girdi", True))
            pipeline_engine.link_library_file(klasor / ad)  # is klasorundeki kopya kutuphanedekine hardlink: diskte tek kopya
    for p in parts:
        if p["tr"] and p["tr"] != p["en"]:
            cache_translation(p["tr"], p["en"])  # ComfyUI'daki Prompt Cevir dugumu de ayni ceviriyi kullansin
    (klasor / "is.json").write_text(json.dumps({
        "hikaye": ayar.get("hikaye", "").strip(), "sabit": sabit, "sureler": durations,
        "renk": float(ayar["renk"]), "netlik": 0, "model": model, "mp": mp, "seed": seed, "parcalar": parts,
        "loralar": loralar, "oran": oran, **({"anahtar": key} if key else {}),
        "svi": svi, **({"devam_is": devam_is} if devam_is else {}),
        **({"bitis_var": True} if isinstance(bitis, web.FileField) else {}),
        **({"h3_gorseller": [ek for _, _, ek in ekler]} if ekler else {}),
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    if model == "h3" and isinstance(h3a := ayar.get("h3_ayar"), dict):  # is basi H3 deney ayari (zincir_h3: adim/shift/lora)
        temiz = {k: h3a[k] for k in ("adim", "shift", "lora", "unet") if k in h3a}
        if h3a.get("memory_optimization") is True:
            temiz["memory_optimization"] = True
        if h3a.get("sparse_attention") is True:
            temiz["sparse_attention"] = True
        if temiz:
            (klasor / "h3_ayar.json").write_text(json.dumps(temiz), encoding="utf-8")
    if target is None and tracking and (is_tracking(tracking["takip"]) or read_tracking(tracking["takip"])):
        shutil.rmtree(klasor)
        return web.json_response({"ok": True})
    draft_tokens = [uuid4().hex] if draft_tracking and not tracking else []
    if draft_tokens:
        tracking = {"takip": draft_tokens[0], "draft_job": True}
    enqueue_job("zincir", f"Zincir · {parts[0]['tr'] or parts[0]['en']}", {"ad": "zincir", "klasor": klasor.name}, **queue_options(job_queue_info(klasor)), job_name=klasor.name, target=target, **queue_options(tracking))
    if previous and target is None:  # duzenlenen is sirada ayni yere gecer, eskisinin klasoru (hic calismadi) gider
        sira[sira.index(previous)] = sira.pop()
        save_queue()
        if previous.get("takip") and not read_tracking(previous["takip"]):
            write_tracking(previous["takip"], hata="Replaced.", state="cancelled")
        delete_job(previous["is_"])
    return web.json_response({"ok": True, **({"draft_tokens": draft_tokens} if draft_tokens else {})})


async def retry_job_request(req):
    """Hatayla duran isi (ComfyUI kapandi, baglanti reddedildi...) ayni tarifle siranin sonuna koyar. Zincirde kaldigi parcadan devam eder."""
    try:
        no = int((await req.json()).get("id"))
    except (TypeError, ValueError):
        return error_response("Geçersiz iş.")
    x = baslayanlar.get(no)
    if not x:
        return error_response("Bu işin kaydı yok (site yeniden başladı); işi elle yeniden başlat.", 404)
    yap = x["yap"]
    if yap.get("ad") not in SIRA_ISLERI:
        return error_response("Bu iş türü artık yok.", 410)
    if any(isinstance(s["yap"], dict) and s["yap"] == yap for s in sira) or (runtime_state.calisan and runtime_state.calisan.get("yap") == yap):
        return error_response("Bu iş zaten sırada.", 409)
    eksik = [yap[k] for k in ("png", "ek", "ek2") if yap.get(k) and not (SIRA_GIRDI / yap[k]).exists()]
    if eksik:
        return error_response("İşin girdi görseli silinmiş; elle yeniden başlat.", 410)
    if yap.get("klasor"):
        if not (ISLER / yap["klasor"] / "is.json").exists():
            return error_response("İş klasörü silinmiş.", 410)
        (ISLER / yap["klasor"] / "bitir").unlink(missing_ok=True)
    enqueue_job(x["tur"], x["baslik"] if x["baslik"].startswith("Yeniden") else f"Yeniden · {x['baslik']}", dict(yap),
                x["prompt"], x["kapak"], x["is_"], x["ayar"])
    return web.json_response({"ok": True})


async def resume_job_request(req):
    name = (await req.json()).get("ad", "")
    if not IS_ADI.fullmatch(name) or not (ISLER / name / "is.json").exists():
        return error_response("İş bulunamadı.", 404)
    if json.loads((ISLER / name / "is.json").read_text(encoding="utf-8")).get("model", "wan") not in pipeline_engine.MODELLER:
        return error_response("Bu iş kaldırılan bir modelle başlamış; devam ettirilemez.", 410)
    (ISLER / name / "bitir").unlink(missing_ok=True)
    enqueue_job("zincir", f"Zincire devam · {name}", {"ad": "zincir", "klasor": name}, **queue_options(job_queue_info(ISLER / name)))
    return web.json_response({"ok": True})


def keyframe_is_queued(ad):
    return any(isinstance(x["yap"], dict) and x["yap"].get("ad") == "zincir" and x["yap"].get("klasor") == ad for x in sira)


@legacy_parameters(ad="name")
def keyframe_job(name, yenile=False):
    """yenile: kare uretilirken ya da is siradayken de olur (dongu eksigi yeniden bulur); video basladiysa olmaz."""
    folder = ISLER / name
    if not IS_ADI.fullmatch(name) or not (folder / "is.json").exists():
        return None, error_response("İş bulunamadı.", 404)
    setting = json.loads((folder / "is.json").read_text(encoding="utf-8"))
    if "oran" in setting:
        setting["oran"] = pipeline_engine.legacy_saved_ratio(setting["oran"])
    if not setting.get("anahtar"):
        return None, error_response("Bu işte anahtar kare kapalı.", 409)
    is_running = durum["calisiyor"] and durum["klasor"] == name
    if yenile:
        if is_running and not durum.get("anahtar"):
            return None, error_response("Video üretiliyor; kareler artık değişmez.", 409)
    elif is_running or keyframe_is_queued(name):
        return None, error_response("İş zaten çalışıyor ya da sırada.", 409)
    return (folder, setting), None


async def approve_keyframes_request(req):
    """Anahtar kareler onaylandi: is siraya girer, kareleri kullanarak videoya gecer."""
    name = (await req.json()).get("ad", "")
    job, h = keyframe_job(name)
    if h:
        return h
    klasor, ayar = job
    if any(not keyframe_path(klasor, i).exists() for i in range(1, len(ayar["parcalar"]) + 1) if not (klasor / f"p{i:02d}" / "tamam").exists()):
        return error_response("Eksik anahtar kare var; önce üretilmeli.", 409)
    (klasor / "anahtar_onay").write_text("1")
    enqueue_job("zincir", f"Zincir · anahtar kareler onaylandı · {name}", {"ad": "zincir", "klasor": name}, **queue_options(job_queue_info(klasor)))
    return web.json_response({"ok": True})


async def regenerate_keyframe_request(req):
    """Tek anahtar kareyi yeniden uret (istenirse bitis tarifi degisir): kare silinir, is siraya girer, eksik kare uretilip yine onay bekler."""
    g = await req.json()
    job, h = keyframe_job(g.get("ad", ""), yenile=True)
    if h:
        return h
    folder, setting = job
    no = int(g.get("no") or 0)
    if not 1 <= no <= len(setting["parcalar"]):
        return error_response("Geçersiz parça.")
    if (folder / f"p{no:02d}" / "tamam").exists():
        return error_response("Bu parça bitti; karesi değişmez.", 409)
    if isinstance(g.get("bitis"), str):
        setting["parcalar"][no - 1]["bitis"] = g["bitis"].strip()[:600]
        (folder / "is.json").write_text(json.dumps(setting, ensure_ascii=False, indent=1), encoding="utf-8")
    keyframe_path(folder, no).unlink(missing_ok=True)
    (folder / "anahtar_onay").unlink(missing_ok=True)
    if not (durum["calisiyor"] and durum["klasor"] == folder.name) and not keyframe_is_queued(folder.name):
        enqueue_job("zincir", f"Anahtar kare {no} yeniden · {folder.name}", {"ad": "zincir", "klasor": folder.name}, **queue_options(job_queue_info(folder)))
    return web.json_response({"ok": True})


async def finish_job_request(req):
    """Biten parcalarla bitir: calisan parca iptal edilir, biten parcalar birlesir, ara kare eklenir; is o kadar parcali sayilir."""
    name = (await req.json()).get("ad", "")
    folder = ISLER / name
    if not IS_ADI.fullmatch(name) or not (folder / "is.json").exists():
        return error_response("İş bulunamadı.", 404)
    if not (folder / "p01" / "tamam").exists():
        return error_response("Henüz biten parça yok.", 409)
    (folder / "bitir").write_text("1")
    if durum["calisiyor"] and durum["klasor"] == name:
        row = runtime_state.calisan
        if row and row.get("batch") and row.get("is_") == name:
            row["cancel_requested"] = True
            save_queue()
        try:
            await asyncio.to_thread(pipeline_engine.request, "/interrupt", b"")
        except OSError as e:
            return error_response(f"ComfyUI'a ulaşılamadı: {e}", 502)
    else:
        enqueue_job("zincir", f"Zinciri bitir · {name}", {"ad": "zincir", "klasor": name}, **queue_options(job_queue_info(folder)))
    return web.json_response({"ok": True})


async def stop_job_request(request):
    row = runtime_state.calisan
    stopping = row and row["tur"] in ("zincir", "duzenle", "muzik", "ses", "rife", "sbs", "buyut")
    if stopping:
        row["cancel_requested"] = True
        save_queue()
    try:
        await asyncio.to_thread(pipeline_engine.request, "/interrupt", b"")
    except OSError as e:
        if stopping and runtime_state.calisan is row:
            row.pop("cancel_requested", None)
            save_queue()
        return error_response(f"ComfyUI'a ulaşılamadı: {e}", 502)
    return web.json_response({"ok": True})


async def api_rife(req):
    g = await req.json()
    if "yol" in g:  # galerideki ComfyUI ciktisi ya da yuklenen video
        video = resolve_source_video(g)
        if not video:
            return error_response("Video bulunamadı.", 404)
        enqueue_job("rife", f"Akıcılaştır · {video.name}", {"ad": "rife", "video": str(video)}, cover=cover_url(video))
        return web.json_response({"ok": True})
    name = g.get("ad", "")
    if not IS_ADI.fullmatch(name) or not (ISLER / name / f"{name}.mp4").exists():
        return error_response("Video bulunamadı.", 404)
    enqueue_job("rife", f"Akıcılaştır · {name}", {"ad": "zincir_rife", "klasor": name}, **queue_options(job_queue_info(ISLER / name)))
    return web.json_response({"ok": True})


async def api_sbs(req):
    """Video: 3D VR (Full SBS), output/vr'a. (Gorsel 2.5D derinligi 2026-11-25'te kaldirildi.)"""
    g = await req.json()
    video = resolve_source_video(g)
    if not video:
        return error_response("Video bulunamadı.", 404)
    if not pipeline_engine.IW3_PYTHON.exists():
        return error_response("iw3 bulunamadı. STUDIO_IW3_ROOT ayarını kontrol edin.", 500)
    enqueue_job("sbs", f"3D VR · {video.name}", {"ad": "sbs", "kaynak": str(video)}, cover=cover_url(video))
    return web.json_response({"ok": True})


@legacy_parameters(hedef="target")
def merge_videos(videolar, target):
    """Videolari sirayla ekler; boyut ve fps ilk videodan, biri bile sesliyse sessizlere sessizlik konur."""
    w, h, _ = pipeline_engine.video_info(videolar[0])
    bilgiler = [video_info(v) for v in videolar]
    sesli = any(b["ses"] for b in bilgiler)
    girdiler, filtre, uclar, sessiz = [x for v in videolar for x in ("-i", str(v))], [], "", len(videolar)
    for i in range(len(videolar)):
        filtre.append(f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={bilgiler[0]['fps']},format=yuv420p[v{i}]")
        uclar += f"[v{i}]"
        if sesli:
            if bilgiler[i]["ses"]:
                source = f"{i}:a"
            else:
                source = f"{sessiz}:a"
                sessiz += 1
                girdiler += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
            filtre.append(f"[{source}]aresample=44100,aformat=channel_layouts=stereo,apad,atrim=0:{bilgiler[i]['sure']}[a{i}]")
            uclar += f"[a{i}]"
    filtre.append(f"{uclar}concat=n={len(videolar)}:v=1:a={int(sesli)}[v]{'[a]' if sesli else ''}")
    return subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *girdiler, "-filter_complex", ";".join(filtre), "-map", "[v]",
                           *(["-map", "[a]", "-c:a", "aac", "-b:a", "192k"] if sesli else []),
                           "-c:v", "libx264", "-crf", "16", "-preset", "veryfast", "-movflags", "+faststart", str(target)], capture_output=True)


async def merge_videos_request(req):
    """Galeride secilen videolar secilis sirasiyla output/birlesik altina tek video olur."""
    videolar = [resolve_source_video(g) for g in (await req.json()).get("ogeler", [])]
    if len(videolar) < 2 or not all(videolar):
        return error_response("En az iki video seç.")
    folder = CIKTI / "birlesik"
    folder.mkdir(exist_ok=True)
    target = folder / f"{time.strftime('%Y%m%d-%H%M%S')}.mp4"
    result = await asyncio.to_thread(merge_videos, videolar, target)
    if result.returncode:
        target.unlink(missing_ok=True)
        return error_response(f"Birleştirilemedi: {result.stderr.decode(errors='replace')[-300:]}", 500)
    write_output_metadata(target, {"tur": "birlestir", "kaynaklar": [relative_output_path(v) for v in videolar]})
    return web.json_response({"yol": relative_output_path(target)})


SES_PERDELER = (0, 2, 3, 4, 5)


async def process_audio_request(req):
    g = await req.json()
    model, step = g.get("model", "mmaudio"), pipeline_engine.MMAUDIO_ADIM
    if model not in pipeline_engine.SES_MODELLER:
        return error_response("Geçersiz ses ayarı.")
    perde = g.get("perde", 0)
    if perde not in SES_PERDELER:
        return error_response("Geçersiz ses perdesi.")
    if "yol" in g:  # ComfyUI ciktisi olan bir video
        video = resolve_output_path(g["yol"])
        if not video or video.suffix.lower() not in (".mp4", ".webm"):
            return error_response("Video bulunamadı.", 404)
        tarif = str(g.get("tarif", "")).strip()
        enqueue_job("ses", f"Videoya ses · {video.name}", {"ad": "ses", "video": str(video), "tarif": tarif, "model": model, "adim": step, "perde": perde}, tarif, cover_url(video))
        return web.json_response({"ok": True})
    name, sesler = g.get("ad", ""), [str(s).strip() for s in g.get("sesler", [])]
    if not IS_ADI.fullmatch(name) or not (ISLER / name / f"{name}.mp4").exists():
        return error_response("Video bulunamadı.", 404)
    count = len(json.loads((ISLER / name / "is.json").read_text(encoding="utf-8"))["parcalar"])
    if len(sesler) != count:
        return error_response(f"{count} parça için ses tarifi bekleniyordu, {len(sesler)} geldi.")
    enqueue_job("ses", f"Zincire ses · {name}", {"ad": "zincir_ses", "klasor": name, "sesler": sesler, "model": model, "adim": step, "perde": perde},
                "\n".join(f"Parça {i + 1}: {s or '(boş, model seçer)'}" for i, s in enumerate(sesler)), job_queue_info(ISLER / name)["kapak"])
    return web.json_response({"ok": True})


@legacy_parameters(boyut="size", guc="strength", adet="count", ek="extra", adim="step", takip="tracking", hedef="target")
def enqueue_image_edit(prompt, model, tr, size, strength, loralar, count, seed, png=None, extra=None, kaydet=True, step=None, mp=None, shift=None, tracking=None, target=None, draft_tokens=None):
    detay = {"tur": "duzenle", "model": model,
               "guc": None if model in pipeline_engine.KREA2EDIT or png is None else strength,
               "boyut": None if png else size, "tr": tr, "en": prompt}
    if loralar:
        detay["loralar"] = [{"dosya": a, "ad": a.removesuffix(".safetensors"), "guc": g} for a, g in loralar]
    if step:
        detay["adim"] = step
    if mp:
        detay["mp"] = mp
    if shift:
        detay["shift"] = shift
    yap = {"ad": "duzenle", "png": queue_image(png), "ek": queue_image(extra, "_ek"), "prompt": prompt, "model": model,
           "guc": strength, "boyut": size, "poz": False, "detay": detay, "loralar": loralar or None, **({"adim": step} if step else {}), **({"mp": mp} if mp else {}), **({"shift": shift} if shift else {})}
    grup = str(time.time_ns()) if count > 1 else None
    for n in range(1, count + 1):
        last = f" ({n}/{count})" if count > 1 else ""
        ek_seed = {"seed": seed + n - 1} if seed is not None else {}
        sira_prompt = f"{tr}\n\n→ {prompt}" if tr and tr != prompt else prompt
        enqueue_job("duzenle", f"Görsel {'düzenle' if png else 'çiz'}{last} · {tr or prompt or '(boş prompt)'}",
                    dict(yap, detay=dict(detay, **ek_seed), grup=grup, **ek_seed), sira_prompt,
                    queue_cover(png) if png else None, settings=dict(detay), save=kaydet, target=target,
                    **({"tracking": draft_tokens[n - 1], "draft_job": True} if draft_tokens else queue_options(tracking or {})))


async def edit_image_request(req):
    """Baslangic gorselini secilen modelle duzenler, gorsel yoksa metinden cizer; sonuc output/duzenle altina yazilir, sayfa durumdan alir."""
    tracking = tracking_options(req)
    if tracking and (is_tracking(tracking['takip']) or read_tracking(tracking['takip'])):
        return web.json_response({'ok': True})
    return await enqueue_image(await req.post(), tracking, draft_tracking=draft_tracking_requested(req))


@legacy_parameters(takip="tracking", hedef="target")
async def enqueue_image(form, tracking, *, target=None, draft_tracking=False):
    prompt, image = form.get("prompt", "").strip(), form.get("gorsel")
    model, tr, size = form.get("model", "krea"), form.get("tr", "").strip(), form.get("boyut", "16:9")
    poz = False  # poz aktarma Qwen-Edit 2511 isterdi; 2511 silindi (2026-11-14)
    if form.get("poz") == "1" or form.get("lora") == "1":
        return error_response("Poz aktarma ve LoRA çıktısı Qwen-Edit 2511 isterdi; 2511 kaldırıldı.")
    if size not in pipeline_engine.BOYUTLAR:
        return error_response("Bilinmeyen boyut.")
    if model in pipeline_engine.KREA2EDIT:  # cikti orani ayri alandan; yoksa giris gorselinin orani (eski davranis)
        size = form.get("k2e_boyut") if form.get("k2e_boyut") in pipeline_engine.BOYUTLAR else "kaynak"
    if model not in pipeline_engine.DUZENLE_MODELLER and model not in pipeline_engine.KREA2EDIT:
        return error_response("Bilinmeyen düzenleme modeli.")
    try:
        strength = min(1.0, max(0.05, float(form.get("guc", 0.6))))
    except ValueError:
        return error_response("Güç sayı olmalı.")
    pngler = []
    for alan in (image, form.get("ek")):
        if not isinstance(alan, web.FileField):
            pngler.append(None)
            continue
        try:
            cikti_ = io.BytesIO()
            ImageOps.exif_transpose(Image.open(alan.file)).convert("RGB").save(cikti_, "PNG")
        except OSError:
            return error_response("Görsel açılamadı (HEIC ise JPG/PNG olarak seç).")
        pngler.append(cikti_.getvalue())
    png, extra = pngler
    if model in pipeline_engine.KREA2EDIT and png is None:
        return error_response("Bu model düzenlemek için görsel ister; metinden çizmek için Krea2 seç.")
    if not prompt and (png is not None or model in pipeline_engine.KREA2EDIT):  # bos prompt yalniz metinden cizimde (2026-11-30)
        return error_response("Prompt gerekli (boş prompt yalnız metinden çizimde).")

    try:
        secilen = json.loads(form.get("loralar") or "[]")
        gecerli = {l["dosya"]: l["ad"] for l in await asyncio.to_thread(list_image_loras)}
        loras = [(x["dosya"], min(3.0, max(-3.0, float(x["guc"])))) for x in secilen if x.get("dosya") in gecerli]
    except (ValueError, TypeError, KeyError):
        return error_response("LoRA seçimi geçersiz.")
    if loras and pipeline_engine.DUZENLE_MODELLER.get(model, {}).get("lorasiz"):
        return error_response("Ek LoRA'lar Krea 2 için; Z-Image'da çalışmaz. LoRA seçimini kaldır ya da Krea seç.")
    # seed (istege bagli, 2026-11-28): LoRA karsilastirmasinda ayni seed ile cizilsin; adet > 1 ise seed, seed+1, ... kullanilir
    try:
        seed = int(form["seed"]) if str(form.get("seed", "")).strip() else None
    except ValueError:
        return error_response("Seed bir sayı olmalı.")
    # adet: ayni prompt N kez (her biri kendi rastgele seed'iyle) siraya girer; en iyi kareyi secip Wan'a gonderilir. LoRA ve poz tek is.
    try:
        adet = min(6, max(1, int(form.get("adet", 1)))) if not poz else 1
    except ValueError:
        adet = 1
    try:  # adim (istege bagli, 2026-12-06): metinden cizimde KSampler adim sayisi; bos = modelin varsayilani
        step = min(50, max(1, int(form["adim"]))) if str(form.get("adim", "")).strip() else None
    except ValueError:
        return error_response("Adım bir sayı olmalı.")
    try:  # mp (istege bagli, 2026-12-06): metinden cizimde megapiksel, oran boyuttan
        mp = min(16.0, max(0.25, float(form["mp"]))) if str(form.get("mp", "")).strip() else None
    except ValueError:
        return error_response("MP bir sayı olmalı.")
    try:  # shift (istege bagli, 2026-12-06): metinden cizimde sabit ornekleme shift'i; bos = Krea2 varsayilani 1.15
        shift = min(5.0, max(0.1, float(form["shift"]))) if str(form.get("shift", "")).strip() else None
    except ValueError:
        return error_response("Shift bir sayı olmalı.")
    if target is None and tracking and (is_tracking(tracking["takip"]) or read_tracking(tracking["takip"])):
        return web.json_response({"ok": True})
    draft_tokens = [uuid4().hex for _ in range(adet)] if draft_tracking and not tracking else []
    enqueue_image_edit(prompt, model, tr, size, strength, loras, 1 if tracking else adet, seed, png, extra,
                      adim=step, mp=mp, shift=shift, takip=tracking, hedef=target, draft_tokens=draft_tokens)
    return web.json_response({"ok": True, "adet": adet, **({"draft_tokens": draft_tokens} if draft_tokens else {})})


def regional_lora(lora, valid):
    file = lora.get("dosya")
    if isinstance(file, str) and file not in valid and file + ".safetensors" in valid:
        file += ".safetensors"
    if not isinstance(file, str) or file not in valid:
        raise ValueError("LoRA dosyasi gecersiz.")
    strength = float(lora["guc"])
    if not math.isfinite(strength):
        raise ValueError("LoRA gucu sonlu bir sayi olmali.")
    return {"dosya": file, "guc": min(3.0, max(-3.0, strength))}


def prepare_regional_job(v, gecerli_loralar, ekler, *, max_adet=6, genel_mp=None):
    if not isinstance(v, dict):
        raise ValueError("JSON nesnesi gerekli.")
    scene = v.get("sahne")
    if not isinstance(scene, str) or not scene.strip():
        raise ValueError("Ortak sahne promptu gerekli.")
    size = v.get("boyut", "4:3")
    if not isinstance(size, str) or size not in pipeline_engine.BOYUTLAR:
        raise ValueError("Bilinmeyen boyut.")
    gelen = v.get("bolgeler", [v.get("sol") or {}, v.get("sag") or {}])
    if not isinstance(gelen, list) or not 2 <= len(gelen) <= 4:
        raise ValueError("2 ile 4 arasinda bolge gonder.")
    yon = v.get("yon", "yatay")
    if yon not in ("yatay", "dikey"):
        raise ValueError("Yerlesim yonu yatay veya dikey olmali.")
    sinirlar = v.get("sinirlar")
    if sinirlar is not None:
        if (not isinstance(sinirlar, list) or len(sinirlar) != len(gelen) - 1
                or any(type(x) is not int or not 1 <= x <= 99 for x in sinirlar)
                or any(b - a < 5 for a, b in zip([0, *sinirlar], [*sinirlar, 100]))):
            raise ValueError("Bolme cizgileri sirali olmali ve her bolge en az %5 yer kaplamali.")
    bolgeler = []
    for no, x in enumerate(gelen, 1):
        if not isinstance(x, dict) or not isinstance(x.get("prompt"), str) or not x["prompt"].strip():
            raise ValueError(f"{no}. bolge icin tarif gerekli.")
        if "loralar" in x and not isinstance(x["loralar"], list):
            raise ValueError(f"{no}. bolgenin LoRA listesi gecersiz.")
        try:
            ll = [regional_lora(l, gecerli_loralar) for l in pipeline_engine.regional_loras(x)]
        except (TypeError, ValueError, KeyError, OverflowError):
            raise ValueError(f"{no}. bolgede kurulu Krea LoRA'lari ve sayisal guc kullan.") from None
        if len(ll) > 6:
            raise ValueError(f"{no}. bolgeye en fazla 6 LoRA eklenebilir.")
        bolgeler.append({"prompt": x["prompt"].strip(), "loralar": ll})
    bolge = {"bolgeler": bolgeler, "yon": yon}
    maske_modu = v.get("maske_modu")
    if maske_modu is not None:
        if maske_modu not in ("sabit", "adaptif"):
            raise ValueError("Maske modu sabit veya adaptif olmali.")
        bolge["maske_modu"] = maske_modu
    if sinirlar is not None:
        bolge["sinirlar"] = sinirlar
    ortak_loralar = v.get("loralar", [])
    if not isinstance(ortak_loralar, list) or any(not isinstance(l, dict) for l in ortak_loralar):
        raise ValueError("Ortak loralar bir liste olmali.")
    try:
        ortak_loralar = [regional_lora(l, ekler) for l in ortak_loralar]
    except (TypeError, ValueError, KeyError, OverflowError):
        raise ValueError("Ortak LoRA listesinde yalniz kurulu karakter disi Krea LoRA'lari ve sayisal guc kullan.") from None
    count = v.get("adet", 1)
    if max_adet == 6:
        try:
            count = min(6, max(1, int(count)))
        except (TypeError, ValueError, OverflowError):
            raise ValueError("Adet sayi olmali.") from None
    if type(count) is not int or not 1 <= count <= max_adet:
        raise ValueError(f"Adet 1 ile {max_adet} arasinda tam sayi olmali.")
    seed = v.get("seed")
    if max_adet == 6 and isinstance(seed, str):
        seed = int(seed) if seed.strip() else None
    if seed is not None and (type(seed) is not int or not 0 <= seed <= 2**64 - count):
        raise ValueError("Seed 0 ile 2^64 arasinda tam sayi olmali ve adet kadar ilerleyebilmeli.")
    tr = v.get("tr", "")
    if not isinstance(tr, str) or len(tr) > 200:
        raise ValueError("Baslik en cok 200 karakter olmali.")
    settings = {}
    for alan, value, alt, ust in (("mp", v.get("mp", genel_mp), 0.25, 16), ("shift", v.get("shift"), 0.1, 5)):
        if value is None:
            continue
        try:
            sayi = float(value)
        except (TypeError, ValueError, OverflowError):
            raise ValueError(f"{alan} sayi olmali.") from None
        if not math.isfinite(sayi):
            raise ValueError(f"{alan} sonlu bir sayi olmali.")
        settings[alan] = min(ust, max(alt, sayi))
    step = v.get("adim")
    if step is not None:
        if type(step) is not int or not 1 <= step <= 50:
            raise ValueError("Adim 1 ile 50 arasinda tam sayi olmali.")
        settings["adim"] = step
    return scene.strip(), size, bolge, ortak_loralar, count, seed, tr.strip(), settings


@legacy_parameters(sahne="scene", boyut="size", adet="count")
def enqueue_regional_job(scene, size, bolge, ortak_loralar, count, seed, tr, settings, *, kaydet=True, draft_tokens=None):
    bolgeler = bolge["bolgeler"]
    butun_loralar = [*ortak_loralar, *(l for b in bolgeler for l in b["loralar"])]
    detay = {"tur": "duzenle", "model": "krea", "boyut": size, "en": scene, "bolgesel": bolge,
             **settings, **({"tr": tr} if tr else {}),
             "loralar": [{**l, "ad": l["dosya"].removesuffix(".safetensors")} for l in butun_loralar]}
    yap = {"ad": "duzenle", "png": None, "ek": None, "prompt": scene, "model": "krea", "guc": 0.6, "boyut": size, "poz": False,
           "loralar": [(l["dosya"], l["guc"]) for l in ortak_loralar] or None, "bolgesel": bolge, **settings}
    grup = str(time.time_ns()) if count > 1 else None
    names = " | ".join(" + ".join(l["dosya"].removesuffix(".safetensors") for l in b["loralar"]) for b in bolgeler)
    for n in range(1, count + 1):
        ek_seed = {"seed": seed + n - 1} if seed is not None else {}
        last = f" ({n}/{count})" if count > 1 else ""
        enqueue_job("duzenle", f"{len(bolgeler)} kisi{last} - {tr or names}",
                    dict(yap, detay=dict(detay, **ek_seed), grup=grup, **ek_seed),
                    scene, settings=dict(detay, **ek_seed), save=kaydet,
                    tracking=draft_tokens[n - 1] if draft_tokens else None, draft_job=bool(draft_tokens))


async def regional_edit_request(req):
    draft_tracking = draft_tracking_requested(req)
    try:
        v = await req.json()
    except (ValueError, web.HTTPBadRequest):
        return error_response("JSON okunamadi.")
    katalog = await asyncio.to_thread(list_image_loras)
    gecerli_loralar = {l["dosya"] for l in katalog}
    ekler = {l["dosya"] for l in katalog if l["grup"] != "character"}
    try:
        hazir = prepare_regional_job(v, gecerli_loralar, ekler)
    except ValueError as e:
        return error_response(str(e))
    draft_tokens = [uuid4().hex for _ in range(hazir[4])] if draft_tracking else []
    enqueue_regional_job(*hazir, draft_tokens=draft_tokens)
    return web.json_response({"ok": True, "adet": hazir[4], **({"draft_tokens": draft_tokens} if draft_tokens else {})})


async def batch_regional_edit_request(req):
    try:
        data = await req.json()
    except (ValueError, web.HTTPBadRequest):
        return error_response("JSON okunamadi.")
    isler = data.get("isler") if isinstance(data, dict) else None
    if not isinstance(isler, list) or not 1 <= len(isler) <= 100:
        return error_response("1 ile 100 arasinda Cok Kisi isi gonder.")
    katalog = await asyncio.to_thread(list_image_loras)
    gecerli_loralar = {l["dosya"] for l in katalog}
    ekler = {l["dosya"] for l in katalog if l["grup"] != "character"}
    ready = []
    toplam = 0
    for i, v in enumerate(isler, 1):
        try:
            job = prepare_regional_job(v, gecerli_loralar, ekler, max_adet=50, genel_mp=data.get("mp"))
        except ValueError as e:
            return error_response(f"{i}. is: {e}")
        toplam += job[4]
        if toplam > 500:
            return error_response("Bir toplu istekte en fazla 500 gorsel isi gonderilebilir.")
        ready.append(job)
    try:
        for job in ready:
            enqueue_regional_job(*job, kaydet=False)
    finally:
        save_queue()
    return web.json_response({"ok": True, "is": len(ready), "adet": toplam})


async def batch_edit_request(req):
    """JSON'daki metinden görsel tariflerini doğrular ve tek tek Zincir sırasına ekler.
    Her tarif: prompt, boyut, adet, seed, loralar, isteğe bağlı model ve tr (sıra başlığı)."""
    try:
        data = await req.json()
    except (ValueError, web.HTTPBadRequest):
        return error_response("JSON okunamadı.")
    isler = data.get("isler") if isinstance(data, dict) else None
    if not isinstance(isler, list) or not 1 <= len(isler) <= 100:
        return error_response("1 ile 100 arasında görsel işi gönder.")
    if any(isinstance(x, dict) and any(k in x for k in ("tur", "id", "kaynak", "bitis")) for x in isler):
        try:
            return web.json_response(batch_plan.submit(data))
        except (ValueError, TypeError, KeyError, OSError) as exc:
            return error_response(str(exc))
    try:
        katalog = await asyncio.to_thread(list_image_loras)
        gecerli_loralar = {l["dosya"] for l in katalog}
        karakter_loralari = [l for l in katalog if l["grup"] == "character"]
        ready = []
        toplam = 0
        for i, x in enumerate(isler, 1):
            if not isinstance(x, dict):
                return error_response(f"{i}. iş bir JSON nesnesi olmalı.")
            prompt = x.get("prompt")
            if not isinstance(prompt, str) or not prompt.strip():
                return error_response(f"{i}. işte prompt gerekli.")
            model = x.get("model", "krea")
            if model not in pipeline_engine.DUZENLE_MODELLER:
                return error_response(f"{i}. işte model bilinmiyor.")
            size = x.get("boyut", "16:9")
            if size not in pipeline_engine.BOYUTLAR:
                return error_response(f"{i}. işte boyut bilinmiyor.")
            count = x.get("adet", 1)
            if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 50:
                return error_response(f"{i}. işte adet 1 ile 50 arasında tam sayı olmalı.")
            toplam += count
            if toplam > 500:
                return error_response("Bir toplu istekte en fazla 500 görsel işi gönderilebilir.")
            seed = x.get("seed")
            if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 2**64 - count):
                return error_response(f"{i}. işte seed 0 ile 2⁶⁴ arasında olmalı; adet kadar ilerleyebilmeli.")
            selected = x.get("loralar", [])
            if not isinstance(selected, list):
                return error_response(f"{i}. işte loralar bir liste olmalı.")
            loralar = []
            for lora in selected:
                # LLM'ler uzantiyi unutabiliyor (2026-12-08): "krea2_sweaty_skin" -> "krea2_sweaty_skin.safetensors"
                if isinstance(lora, dict) and isinstance(lora.get("dosya"), str) and lora["dosya"] not in gecerli_loralar \
                        and lora["dosya"] + ".safetensors" in gecerli_loralar:
                    lora = {**lora, "dosya": lora["dosya"] + ".safetensors"}
                if not isinstance(lora, dict) or lora.get("dosya") not in gecerli_loralar:
                    return error_response(f"{i}. işte LoRA dosyası geçersiz.")
                try:
                    strength = float(lora["guc"])
                except (KeyError, TypeError, ValueError, OverflowError):
                    return error_response(f"{i}. işte LoRA gücü sayı olmalı.")
                if not math.isfinite(strength):
                    return error_response(f"{i}. işte LoRA gücü sonlu bir sayı olmalı.")
                loralar.append((lora["dosya"], min(3.0, max(-3.0, strength))))
            if loralar and pipeline_engine.DUZENLE_MODELLER[model].get("lorasiz"):
                return error_response(f"{i}. işte seçilen model ek LoRA desteklemiyor.")
            # Karakter tetigi promptta var ama karakter LoRA'si unutulmussa ekle (2026-12-08: Gemma 5 tarifin 5'inde de unuttu)
            if model == "krea":
                kucuk = prompt.lower()
                for lora in karakter_loralari:
                    trigger, dosya = lora["tetik"].strip().lower(), lora["dosya"]
                    if trigger and f"photo of {trigger}." in kucuk and all(d != dosya for d, _ in loralar):
                        strength = lora["varsayilan_guc"]
                        loralar.append((dosya, strength if strength is not None else 1.0))
            tr = x.get("tr", "")
            if not isinstance(tr, str) or len(tr) > 200:
                return error_response(f"{i}. işte tr (başlık) en çok 200 karakterlik metin olmalı.")
            # İşin MP değeri yoksa genel değer, o da yoksa modelin varsayılanı kullanılır.
            mp = x.get("mp", data.get("mp"))
            if mp is not None and str(mp).strip():
                try:
                    mp = min(16.0, max(0.25, float(mp)))
                except (TypeError, ValueError):
                    return error_response(f"{i}. işte mp sayı olmalı.")
            else:
                mp = None
            ready.append((prompt.strip(), model, tr.strip(), size, count, seed, loralar, mp))
    except (TypeError, KeyError):
        return error_response("İş listesi biçimi geçersiz.")

    # her iste tum sirayi diske yazmak 500 iste sunucuyu kilitlerdi; ekleme bitince tek kayit
    try:
        for prompt, model, tr, size, count, seed, loralar, mp in ready:
            enqueue_image_edit(prompt, model, tr, size, 0.6, loralar, count, seed, kaydet=False, mp=mp)
    finally:
        save_queue()
    return web.json_response({"ok": True, "is": len(ready), "adet": toplam})


async def upscale_request(req):
    """Galerideki gorseli ya da videoyu 2x buyutur. {"olcek": 4}: gorsel 4x (video hep 2x)."""
    g = await req.json()
    olcek = 4 if g.get("olcek") == 4 else 2
    source = resolve_source_video(g) if g.get("is_") else resolve_output_path(g.get("yol", ""))
    if not source:
        return error_response("Dosya bulunamadı.", 404)
    if source.suffix.lower() in (".mp4", ".webm"):
        olcek = 2
    enqueue_job("buyut", f"Büyüt {olcek}× · {source.name}", {"ad": "buyut", "kaynak": str(source), "olcek": olcek}, cover=cover_url(source))
    return web.json_response({"ok": True})


async def upload_video_request(req):
    """Telefondan ya da PC'den gelen video output/yukle altina mp4 olarak girer; galeride diger ciktilar gibi islenir."""
    alan = await (await req.multipart()).next()  # client_max_size'a takilmasin diye diske akitilir
    if alan is None or alan.name != "video" or not alan.filename:
        return error_response("Video seçilmedi.")
    folder = CIKTI / "yukle"
    folder.mkdir(exist_ok=True)
    name = f"{time.strftime('%Y%m%d-%H%M%S')}_{re.sub(r'[^\w-]', '_', Path(alan.filename).stem)[:40]}"
    raw = folder / f"{name}.yukleniyor"
    with raw.open("wb") as f:
        while part := await alan.read_chunk(2**20):
            f.write(part)
    # iPhone .mov da gelir; yeniden kodlamadan mp4 kabina alinir
    result = await asyncio.to_thread(subprocess.run, ["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-map", "0:v:0", "-map", "0:a:0?",
                                                     "-c", "copy", "-movflags", "+faststart", str(folder / f"{name}.mp4")], capture_output=True)
    raw.unlink()
    if result.returncode:
        (folder / f"{name}.mp4").unlink(missing_ok=True)
        return error_response("Video açılamadı (bozuk ya da desteklenmeyen dosya).")
    return web.json_response({"ok": True, "yol": f"yukle/{name}.mp4"})


async def upload_image_request(req):
    """Disaridan gelen gorsel metinden gorsel ciktisi gibi output/duzenle altina girer (ayni ad kalibi + detay dosyasi);
    Buyut diger ciktilardaki gibi calisir. PNG'ye sahte workflow gomulmez, detayda "yuklendi" isareti kalir.
    tr/en: istege bagli prompt."""
    form = await req.post()
    alan = form.get("gorsel")
    if not isinstance(alan, web.FileField):
        return error_response("Görsel seçilmedi.")
    try:
        img = ImageOps.exif_transpose(Image.open(alan.file)).convert("RGB")
    except OSError:
        return error_response("Görsel açılamadı (HEIC ise JPG/PNG olarak seç).")
    tr, en = form.get("tr", "").strip(), form.get("en", "").strip()
    w, h = img.size
    size = min(pipeline_engine.BOYUTLAR, key=lambda b: abs(math.log(pipeline_engine.BOYUTLAR[b][0] / pipeline_engine.BOYUTLAR[b][1] * h / w)))  # en yakin en-boy orani
    ts = time.strftime("%Y%m%d-%H%M%S")
    folder = CIKTI / "duzenle"
    sayac = 1
    while (folder / f"{ts}_{sayac:05d}_.png").exists():  # ayni saniyede birden fazla: ComfyUI gibi sayac artar
        sayac += 1
    target = folder / f"{ts}_{sayac:05d}_.png"
    await asyncio.to_thread(img.save, target, "PNG", compress_level=4)
    write_output_metadata(target, {"tur": "duzenle", "model": "krea", "guc": None, "boyut": size, "tr": tr, "en": en,  # sure_sn yok: tahminleri bozmasin
                      "yuklendi": alan.filename})
    return web.json_response({"ok": True, "yol": relative_output_path(target)})


# ---------- sira ve durum ----------


SIRA_ORIJINAL = None  # "Karıştır"dan onceki is id sirasi; None = karistirilmamis


def update_queue_batch(g):
    """Secili isler tek seferde (sira-secim.js, 2026-12-02, kullanıcı): {"islem": "toplu_sil"} siradan cikarir;
    {"islem": "toplu_tasi", "hedef": n} secilenleri kendi aralarindaki sirayla, simdiki listedeki n. isin onune (n = uzunluk: sona) koyar."""
    idler = set(g.get("idler") or [])
    secilen = [x for x in sira if x["id"] in idler]
    if not secilen:
        return error_response("Seçilen işler sırada yok (başlamış olabilir).", 404)
    kalan = [x for x in sira if x["id"] not in idler]
    if g["islem"] == "toplu_sil":
        if any(x["tur"] == "qwen" for x in secilen):
            oturum["durum"] = None
        for x in secilen:
            if x.get("takip") and not read_tracking(x["takip"]):
                write_tracking(x["takip"], hata="Cancelled.", state="cancelled")
        sira[:] = kalan
    else:
        try:
            n = int(g.get("hedef"))
        except (TypeError, ValueError):
            return error_response("Hedef geçersiz.")
        # hedefin onundeki ilk secili olmayan is; yoksa sona
        sonraki = next((x for x in sira[max(0, n):] if x["id"] not in idler), None)
        j = kalan.index(sonraki) if sonraki else len(kalan)
        sira[:] = kalan[:j] + secilen + kalan[j:]
    save_queue()
    return web.json_response({"ok": True, "adet": len(secilen)})


async def update_queue_request(req):
    g = await req.json()
    if g.get("islem") in ("karistir", "karistir_geri"):  # sira-secim.js "Karıştır" / "Orijinal sıra" (2026-12-08, kullanıcı)
        global SIRA_ORIJINAL
        if g["islem"] == "karistir":
            import random
            if SIRA_ORIJINAL is None:  # ilk karistirmadan onceki sira saklanir; tekrar karistirmak onu ezmez
                SIRA_ORIJINAL = [x["id"] for x in sira]
            random.shuffle(sira)
        elif SIRA_ORIJINAL is not None:
            yer = {id_: i for i, id_ in enumerate(SIRA_ORIJINAL)}  # sonradan eklenenler mevcut siralariyla sona
            sira.sort(key=lambda x: yer.get(x["id"], len(yer)))
            SIRA_ORIJINAL = None
        save_queue()
        return web.json_response({"ok": True, "adet": len(sira)})
    if g.get("islem") in ("toplu_sil", "toplu_tasi"):
        return update_queue_batch(g)
    i = next((i for i, x in enumerate(sira) if x["id"] == g.get("id")), None)
    if i is None:
        return error_response("Sırada böyle bir iş yok (başlamış olabilir).", 404)
    if g.get("islem") in ("kurtarma_devam", "kurtarma_yeniden"):
        row = sira[i]
        if not row.get("recovery"):
            return error_response("Bu iş kurtarma incelemesinde değil.", 409)
        yap = dict(row["yap"])
        if g["islem"] == "kurtarma_yeniden":
            if yap.get("ad") == "duzenle":
                yap["recovery_id"] = uuid4().hex
            elif yap.get("ad") == "muzik":
                yap["name"] = uuid4().hex
            elif yap.get("ad") == "zincir":
                source = ISLER / yap["klasor"]
                if not IS_ADI.fullmatch(yap["klasor"]) or not (source / "is.json").is_file():
                    return error_response("Video işinin girdileri bulunamadı.", 410)
                while (target := ISLER / datetime.now().strftime("%Y%m%d-%H%M%S")).exists():
                    await asyncio.sleep(0.2)
                target.mkdir()
                try:
                    for path in [source / n for n in ("is.json", "baslangic.png", "bitis.png", "h3_ayar.json")]:
                        if path.is_file():
                            shutil.copy2(path, target / path.name)
                    for path in source.glob("h3_gorsel_*.png"):
                        shutil.copy2(path, target / path.name)
                except OSError:
                    shutil.rmtree(target)
                    raise
                yap["klasor"] = target.name
                row.update(is_=target.name, **job_queue_info(target))
        row.update(yap=yap, baslat=get_queued_job(yap), tut=None)
        row.pop("recovery", None)
        row.pop("yarim", None)
        save_queue()
        return web.json_response({"ok": True})
    if sira[i].get("batch") and g.get("islem") in ("duzenle", "gorsel_kaydet", "yeniye_al"):
        return error_response("Bagimli toplu isler bu formdan duzenlenemez.")
    if g.get("islem") == "sil":
        x = sira.pop(i)
        if x.get("takip") and not read_tracking(x["takip"]):
            write_tracking(x["takip"], hata="Cancelled.", state="cancelled")
        if x["tur"] == "qwen":
            oturum["durum"] = None
    elif g.get("islem") == "duzenle":  # sira bu iste durur; Baslat yerine koyar, birak serbest birakir
        yap = sira[i]["yap"] if isinstance(sira[i]["yap"], dict) else {}
        if not sira[i]["is_"] and yap.get("ad") != "duzenle":
            return error_response("Bu iş düzenlenemez.")
        sira[i]["tut"] = time.time()
        if sira[i]["is_"]:
            return web.json_response({"is_": sira[i]["is_"]})
        # gorsel isi: sayfa kartin icinde prompt (ve i2i ise guc) duzenler, "gorsel_kaydet" ile yazar
        guc_var = bool(yap.get("png")) and yap.get("model") not in pipeline_engine.KREA2EDIT
        lorasiz = bool(pipeline_engine.DUZENLE_MODELLER.get(yap.get("model"), {}).get("lorasiz"))
        return web.json_response({"gorsel": {"prompt": yap.get("prompt", ""), "guc": yap.get("guc"), "guc_var": guc_var, "model": yap.get("model"),
                                             "lorasiz": lorasiz, "loralar": [{"dosya": a, "guc": g} for a, g in (yap.get("loralar") or [])]}})
    elif g.get("islem") == "gorsel_kaydet":  # sirada bekleyen gorsel isinin promptu/gucu (2026-11-18)
        yap = sira[i]["yap"] if isinstance(sira[i]["yap"], dict) else {}
        if yap.get("ad") != "duzenle":
            return error_response("Bu iş düzenlenemez.")
        prompt = str(g.get("prompt") or "").strip()
        if not prompt:
            return error_response("Prompt boş olamaz.")
        prompt_degisti = prompt != yap.get("prompt")
        yap["prompt"] = prompt
        if g.get("guc") is not None and yap.get("png") and yap.get("model") not in pipeline_engine.KREA2EDIT:
            try:
                yap["guc"] = round(min(1.0, max(0.05, float(g["guc"]))), 2)
            except (TypeError, ValueError):
                return error_response("Güç geçersiz.")
        if isinstance(g.get("loralar"), list):  # gonderilmezse LoRA'lar degismez
            try:
                gecerli = {l["dosya"] for l in await asyncio.to_thread(list_image_loras)}
                loralar = [(x["dosya"], round(min(3.0, max(-3.0, float(x["guc"]))), 2)) for x in g["loralar"] if x.get("dosya") in gecerli]
            except (ValueError, TypeError, KeyError, AttributeError):
                return error_response("LoRA seçimi geçersiz.")
            if loralar and pipeline_engine.DUZENLE_MODELLER.get(yap.get("model"), {}).get("lorasiz"):
                return error_response("Ek LoRA'lar Krea 2 için; bu modelde çalışmaz.")
            yap["loralar"] = loralar or None
            for d_ in (yap.get("detay"), sira[i].get("ayar")):
                if isinstance(d_, dict):
                    if loralar:
                        d_["loralar"] = [{"dosya": a, "ad": a.removesuffix(".safetensors"), "guc": gg} for a, gg in loralar]
                    else:
                        d_.pop("loralar", None)
        for d_ in (yap.get("detay"), sira[i].get("ayar")):
            if isinstance(d_, dict):
                d_.update(en=prompt, tr="")
                if yap.get("png") and yap.get("model") not in pipeline_engine.KREA2EDIT:
                    d_["guc"] = yap.get("guc")
        sira[i].update(prompt=prompt, baslat=get_queued_job(yap), tut=None)
        if prompt_degisti:  # eski baslik yeni promptu anlatmaz, kullanıcı karistiriyordu (2026-12-01)
            onek = sira[i]["baslik"].split(" · ", 1)[0]
            sira[i]["baslik"] = f"{onek} · {prompt_title(prompt, 50)} (düzenlendi)"
        elif not sira[i]["baslik"].endswith("(düzenlendi)"):
            sira[i]["baslik"] = sira[i]["baslik"][:66] + " (düzenlendi)"
    elif g.get("islem") == "yeniye_al":  # gorsel isi siradan cikar, ayarlariyla Yeni formuna doner (2026-11-25); sayfa yeniden baslatir
        yap = sira[i]["yap"] if isinstance(sira[i]["yap"], dict) else {}
        if yap.get("ad") != "duzenle":
            return error_response("Bu iş Yeni'ye alınamaz.")

        @legacy_parameters(ad="name")
        def girdi(name):
            path = SIRA_GIRDI / name if name else None
            return base64.b64encode(path.read_bytes()).decode() if path and path.is_file() else None
        d = yap.get("detay") or {}
        response = {"model": yap.get("model"), "prompt": yap.get("prompt", ""), "tr": d.get("tr", ""), "guc": yap.get("guc"), "boyut": yap.get("boyut"),
                 "mp": yap.get("mp", d.get("mp")),
                 "loralar": [{"dosya": a, "guc": gg} for a, gg in (yap.get("loralar") or [])],
                 "png": await asyncio.to_thread(girdi, yap.get("png")), "ek": await asyncio.to_thread(girdi, yap.get("ek"))}
        row = sira.pop(i)
        if row.get("draft_job") and not read_tracking(row["takip"]):
            write_tracking(row["takip"], hata="Removed from queue.", state="cancelled")
        save_queue()
        return web.json_response({"gorsel": response})
    elif g.get("islem") == "birak":
        sira[i]["tut"] = None
    elif g.get("islem") in ("yukari", "asagi"):
        j = max(0, min(len(sira) - 1, i + (-1 if g["islem"] == "yukari" else 1)))
        sira[i], sira[j] = sira[j], sira[i]
    else:
        return error_response("Bilinmeyen işlem.")
    save_queue()
    return web.json_response({"ok": True})


def queue_automatic_loras(x):
    yap = x["yap"] if isinstance(x["yap"], dict) else {}
    if yap.get("ad") != "duzenle":
        return []
    if bolgesel := yap.get("bolgesel"):
        secili = {l["dosya"] for b in pipeline_engine.get_regions(bolgesel) for l in pipeline_engine.regional_loras(b)}
        secili.update(ad for ad, _ in yap.get("loralar") or [])
    elif yap.get("png") or (yap.get("prompt") or "").strip():
        secili = {ad for ad, _ in yap.get("loralar") or []}
    else:
        return []
    model = pipeline_engine.DUZENLE_MODELLER.get(yap.get("model"), {})
    return [{"ad": ad.removesuffix(".safetensors"), "guc": guc} for ad, guc in pipeline_engine.automatic_krea_loras(model, secili)]


def queue_aspect_ratio(x):
    """Siradaki isin cikti en-boy orani (zincir.BOYUTLAR anahtari), giris gorselinin oraniysa "kaynak", bilinmiyorsa None (sira kartinda rozet)."""
    yap = x["yap"] if isinstance(x["yap"], dict) else {}
    if yap.get("ad") == "batch_prepare":
        job = yap["job"]
        fields = job["fields"]
        if job["video"] or (job["kind"] == "i2i" and fields["model"] not in pipeline_engine.KREA2EDIT):
            return "kaynak"
        return fields["boyut"]
    if yap.get("ad") == "duzenle":  # Krea i2i giris gorselinin boyutunda kalir; Krea2 Edit k2e_boyut ya da "kaynak"
        return "kaynak" if yap.get("png") and yap.get("model") not in pipeline_engine.KREA2EDIT else yap.get("boyut")
    if yap.get("ad") == "zincir" and isinstance(x.get("ayar"), dict):  # baslangic karesi varsa video onun oraninda
        return "kaynak" if x.get("kapak") else x["ayar"].get("oran")
    return None


_comfy_mesgul = [0.0, None]  # [zaman, sonuc]


async def cached_comfy_queue():
    """Sayfa 3 sn'de bir sorar, birden cok sekme/telefon da olabilir; ComfyUI yogunken /queue yavas cevaplar.
    Gosterim icin 5 sn eski cevap yeter (karar veren yerler comfy_kuyrukta'yi dogrudan cagirir)."""
    if time.time() - _comfy_mesgul[0] > 5:
        _comfy_mesgul[:] = [time.time(), await asyncio.to_thread(fetch_comfy_queue)]
    return _comfy_mesgul[1]


async def generation_estimate_request(req):
    q = req.query
    try:
        if q.get("tur") == "video":
            mp, sn = float(q["mp"]), float(q["sn"])
            if not (math.isfinite(mp) and mp > 0 and math.isfinite(sn) and sn > 0):
                return error_response("Gecersiz video ayarlari.")
            model = q.get("model", "h3")
            if model == "h3":
                tahmin = await asyncio.to_thread(queue_estimates.estimate_h3_time, mp, sn)
            elif model in pipeline_engine.MODELLER:
                parts = int(q.get("parts", 1))
                if not 1 <= parts <= 100:
                    return error_response("Geçersiz parça sayısı.")
                from jobs import calibration
                query = {"kind": "video", "model": model, "mode": "keyframe" if q.get("keyframe") == "1" else "normal",
                         "mp": mp, "seconds": sn, "parts": parts, "tokens": 0}
                tahmin = await asyncio.to_thread(lambda: calibration.predict(query, calibration.samples()) or
                    calibration.predict(query, queue_estimates._legacy_samples(int(time.time() // 60))))
            else:
                return error_response("Bilinmeyen video modeli.")
        else:
            model, size = q["model"], q["boyut"]
            count = int(q["adet"])
            mp = float(q["mp"]) if "mp" in q else None
            if model not in pipeline_engine.DUZENLE_MODELLER or not 1 <= count <= 100 or (mp is not None and not 0.05 <= mp <= 16):
                return error_response("Gecersiz gorsel ayarlari.")
            step = int(q.get("adim", 8))
            karakter = int(q.get("prompt_karakter", 0))
            ascii_disi = int(q.get("prompt_ascii_disi", 0))
            if not (1 <= step <= 50 and 0 <= ascii_disi <= karakter <= 1_000_000):
                return error_response("Gecersiz prompt veya adim ayari.")
            token = estimate_tokens(karakter, ascii_disi) if "prompt_karakter" in q else None
            job = {"yap": {"ad": "duzenle", "model": model, "boyut": size, "mp": mp, "adim": step,
                           "tokens": token or 0, "png": q.get("gorselli") == "1"}}
            bir = await asyncio.to_thread(queue_estimates.estimate_queue_time, job)
            tahmin = bir["sn"] * count if bir["sn"] is not None else None
    except (KeyError, ValueError, TypeError):
        return error_response("Gecersiz tahmin istegi.")
    return web.json_response({"sn": tahmin, **({"prompt_token_tahmini": token} if q.get("tur") != "video" else {})})


async def status_snapshot():
    from twod.draft_jobs import queue_labels
    labels = queue_labels()
    comfy_kuyruk = await cached_comfy_queue()
    response = dict(durum, cevirici_acik=bool(runtime_state.cevirici and runtime_state.cevirici.surec), is_=None, bekci=None,
                 qwen={"durum": oturum["durum"], "hata": oturum["hata"],
                       "kalan_sn": max(0, OTURUM_BOSTA_SN - (time.time() - max(oturum["son"], runtime_state.cevirici_son))) if oturum["durum"] == "acik" else None},
                 yan=dict(yan, gecen_sn=time.time() - yan["bas"] if yan["bas"] else None, seri=DUZEN_SERI.get(yan.get("grup"), [])),
                 sira=[dict({k: x[k] for k in ("id", "tur", "baslik", "prompt", "kapak", "is_", "tut", "ayar")},
                            **labels.get(x["id"], {}), gorsel_is=isinstance(x["yap"], dict) and x["yap"].get("ad") == "duzenle", oran=queue_aspect_ratio(x),
                            batch=bool(x.get("batch")), batch_kind=x.get("batch_kind"), recovery=x.get("recovery"),
                            oto_loralar=loralar, oto_lora=next(iter(loralar), None),
                            tahmin=queue_estimates.estimate_queue_time(x)) for x in sira for loralar in [queue_automatic_loras(x)]],
                 sira_karisik=SIRA_ORIJINAL is not None and len(sira) > 1,
                 # islemcide GPU sirasindan bagimsiz suren foto isi (cpu_sira_yurut)
                 cpu_is={"id": runtime_state.cpu_calisan["id"], "baslik": runtime_state.cpu_calisan["baslik"], "kapak": runtime_state.cpu_calisan["kapak"], "parca": runtime_state.cpu_calisan.get("parca"),
                         "gecen_sn": time.time() - runtime_state.cpu_calisan["bas"] if runtime_state.cpu_calisan.get("bas") else None}
                 if runtime_state.cpu_calisan and not runtime_state.cpu_calisan.get("bitti") else None,
                 comfy_mesgul=bool(comfy_kuyruk), comfy_erisilebilir=comfy_kuyruk is not None, onizleme=runtime_state.onizleme_no if runtime_state.son_onizleme else 0,
                 lora_egitim=training_service.is_running())
    running = runtime_state.calisan
    response["active_draft_label"] = labels.get(running["id"]) if running else None
    if running and yan["calisiyor"] and yan.get("sira_id") == running["id"] and isinstance(yap := running.get("yap"), dict):
        aktif = {"baslik": running["baslik"], "prompt": yap.get("prompt") or running.get("prompt"),
                 "model": yap.get("model"), "oran": queue_aspect_ratio(running)}
        if yap.get("ad") == "duzenle" and not yap.get("png") and yap.get("model") in pipeline_engine.DUZENLE_MODELLER and yap.get("boyut") in pipeline_engine.BOYUTLAR:
            boyut_hesapla = pipeline_engine.krea_image_dimensions if yap.get("model") == "krea" else pipeline_engine.image_dimensions
            aktif["piksel"] = boyut_hesapla(yap["boyut"], yap.get("mp"))
        response["yan"]["is_ayar"] = aktif
    baslangicta_biten = response.pop("baslangicta_biten", ())
    if response["calisiyor"] and response.get("bas"):
        response["gecen_sn"] = time.time() - response["bas"]
    if response["klasor"]:
        response["is_"] = await asyncio.to_thread(summarize_job, response["klasor"])
        if response["calisiyor"] and response.get("bas") and (response["is_"] or {}).get("model") == "h3":
            t = await asyncio.to_thread(queue_estimates.estimate_video_time, response["klasor"], baslangicta_biten)
            if t["sn"]:
                response["h3_kalan"] = {"tahmin_sn": t["sn"], "gecen_sn": response["gecen_sn"]}
    response["uretim_telemetri"] = uretim.snapshot()
    response["son_durdurulan"] = dict(runtime_state.son_durdurulan)
    response["hardware"] = hardware_snapshot()
    panel = BEKCI / "watchdog_panel.json"
    yas = time.time() - panel.stat().st_mtime if panel.exists() else None
    if yas is not None and yas < 15:
        # yas: sayfa geri sayimi panelin yazildigi andan baslatsin; ayni panel iki yoklamada gelince sayi geri sicramasin
        bekci = json.loads(panel.read_text(encoding="utf-8-sig"))
        response["bekci"] = dict(bekci, yas=yas)
    # log yanitin 2/3'u; istemci elindeki logun imzasini (?log=) yollar, ayniysa log gonderilmez. Eski arayuz parametresiz, hep tam alir.
    response["log_no"] = format(zlib.crc32("\n".join(response["log"]).encode()), "x")
    return response


async def status_request(req):
    response = await status_snapshot()
    if req.query.get("log") == response["log_no"]:
        del response["log"]
    return web.json_response(response)


def workflow_defaults():
    try:
        taban = pipeline_engine.load_workflow_from_history()
    except OSError:  # ComfyUI kapali: kayitli I2V workflow dosyasi
        taban = pipeline_engine.load_saved_i2v_workflow()
    nid = pipeline_engine.find_node(taban, "PrimitiveStringMultiline", "SABIT")
    return taban[nid]["inputs"]["value"] if nid else ""


async def workflow_defaults_request(request):
    try:
        return web.json_response({"sabit": await asyncio.to_thread(workflow_defaults)})
    except SystemExit as e:  # kayitli workflow da yoksa zincir sys.exit ile mesaj verir
        return error_response(str(e), 404)


# ---------- uygulama: route listesi ve acilis ----------


def main():
    ISLER.mkdir(exist_ok=True)
    (KAPAK / "sira").mkdir(parents=True, exist_ok=True)
    SIRA_GIRDI.mkdir(parents=True, exist_ok=True)
    load_queue()
    last = sorted(p.parent.name for p in ISLER.glob("*/is.json"))
    if last:
        durum["klasor"] = last[-1]

    app = create_application()
    print(f"API:        {studio_url('api/v1/docs', 'localhost', PORT)}")
    print(f"2D Studio:  {studio_url('', 'localhost', PORT)}")
    web.run_app(app, host="127.0.0.1" if zincir_guvenlik.SADECE_EV else "0.0.0.0", port=PORT, print=None)


def create_application():
    app = web.Application(client_max_size=64 * 2**20)
    app["batch_prepare"] = lambda row: batch_plan.prepare(row, enqueue_image, enqueue_video)
    zincir_guvenlik.install_access_guard(app)
    from server.events import EventHub
    hub = EventHub(status_snapshot, ISLER, CIKTI, BEKCI, runtime_state.PUANLAR, pipeline_engine.LIB, runtime_state.SIRA_DOSYA.parent / 'zincir_twod_tasks')
    app.on_shutdown.append(hub.shutdown)
    app.add_routes([
        web.get("/api/ses-galeri", audio_gallery.list_audio),
        web.get("/api/ses-kapak", audio_gallery.cover_image),
        web.post("/api/ses-kapak", audio_gallery.cover_update),
        web.post("/api/ses-baslik", audio_gallery.update_title),
        web.get("/api/ses-dalgasi", audio_gallery.waveform),
        web.get("/studio-audio/{path:.*}", audio_gallery.serve_audio),
        web.get("/api/muzik-modeller", studio_music.list_music_models),
        web.post("/api/muzik-referans", studio_music.upload_reference),
        web.get("/studio-voice/{name}", studio_music.reference_file),
        web.post("/api/muzik", studio_music.queue_music),
        web.get("/api/muzik", studio_music.list_music),
        web.get("/studio-music/{name}", studio_music.serve_music),
        web.get("/api/events", hub.connect),
        web.get("/manifest.json", manifest),
        web.get("/v2", redirect_to_studio),
        web.get("/v2/{yol:.*}", redirect_to_studio),
        web.get("/api/album-defaults", audio_gallery.album_defaults),
        web.static("/images/album-defaults", FRONTEND / "public" / "images" / "album-defaults"),
        web.static("/icons", FRONTEND / "static" / "icons"),
        web.get("/ikon/{path:.*}", legacy_icon),
        web.static("/kapak/sira", KAPAK / "sira"),
        web.post("/api/cevir", translate_prompt_request),
        web.post("/api/gceviri", translate_images_request),
        web.post("/api/qwen_oturum", handle_model_session),
        web.get("/api/llm_model", handle_model_selection), web.post("/api/llm_model", handle_model_selection),
        web.post("/api/foto_prompt", create_reference_prompt), web.post("/api/foto_uret", generate_from_reference),
        web.post("/api/qwen_bol", split_story_request),
        web.post("/api/baslat", start_request),
        web.post("/api/devam", resume_job_request),
        web.post("/api/yeniden_dene", retry_job_request),
        web.post("/api/anahtar_onay", approve_keyframes_request),
        web.post("/api/anahtar_yenile", regenerate_keyframe_request),
        web.post("/api/durdur", stop_job_request),
        web.post("/api/bitir", finish_job_request),
        web.post("/api/rife", api_rife),
        web.post("/api/sbs", api_sbs),
        web.post("/api/birlestir", merge_videos_request),
        web.post("/api/ses", process_audio_request),
        web.post("/api/duzenle", edit_image_request),
        web.post("/api/duzenle_toplu", batch_edit_request),
        web.post("/api/bolgesel", regional_edit_request),
        web.post("/api/bolgesel_toplu", batch_regional_edit_request),
        web.post("/api/buyut", upscale_request),
        web.post("/api/video_yukle", upload_video_request),
        web.post("/api/gorsel_yukle", upload_image_request),
        web.post("/api/sira", update_queue_request),
        web.get("/api/detay", details_request),
        web.get("/api/soyaagaci", lineage_request),
        web.get("/girdi/{ad}", input_file),
        web.get("/kutuphane/{id}", library_file),
        web.get("/kutuphane_kucuk/{id}", library_thumbnail_file),
        web.post("/api/kutuphane_yukle", upload_library_reference),
        web.get("/sahne/{no}.jpg", scene_image_path),
        web.get("/api/sahne_gorseller", list_scene_images),
        web.get("/api/sahne_puanlar", list_scene_ratings),
        web.post("/api/sahne_onizleme", preview_scene),
        web.post("/api/sahne_kuyruk", queue_scene),
        web.post("/api/sahne_gorsel", serve_scene_image),
        web.post("/api/duzenle_tekrar", edit_again_request),
        *trash_service.routes(),
        web.post("/api/comfy_yeniden", restart_comfy_request),
        web.get("/api/studio_config", get_settings),
        web.get("/api/studio_config/check", check_settings),
        web.post("/api/studio_config/pick_path", pick_settings_path),
        web.post("/api/studio_config/validate", validate_settings_request),
        web.post("/api/studio_config", put_settings),
        web.post("/api/comfy_kapat", stop_comfy_request),
        web.post("/api/kapat", shutdown_request),
        web.post("/api/hepsi_yeniden", restart_all_request),
        web.post("/api/web_yeniden", restart_server_request),
        web.post("/api/pc_hazirla", prepare_pc_restart_request),
        web.post("/api/pc_yeniden", restart_pc_request),
        web.post("/api/pc_iptal", cancel_pc_restart_request),
        web.get("/api/loralar", list_loras_request),
        web.get("/api/gorsel_loralar", list_image_loras_request),
        web.get("/api/krea_otomatik_loralar", automatic_loras_request),
        web.post("/api/krea_otomatik_loralar", automatic_loras_request),
        web.get("/api/lora_kapaklari", list_lora_covers),
        web.post("/api/lora_klasoru", open_lora_folder),
        web.post("/api/lora_civitai", fetch_lora_previews),
        web.post("/api/klasorde_goster", show_in_folder_request),
        web.post("/api/lora_not", update_lora_notes),
        web.get("/api/durum", status_request),
        web.get("/api/isler", list_jobs_request),
        web.get("/api/workflow_sabit", workflow_defaults_request),
        web.get("/api/h3_ayar", h3_settings_request),
        web.get("/api/uretim_tahmini", generation_estimate_request),
        web.get("/api/profiller", list_profiles_request),
        web.get("/api/parcalar", list_segments_request),
        web.post("/api/parca", segment_request),
        web.post("/api/profil", profile_request),
        web.get("/api/bekci_log", watchdog_log_request),
        web.get("/api/h3_specs", api_h3_specs),
        web.get("/api/uretim_olcumleri", generation_measurements_request),
        web.get("/api/galeri", list_gallery_request),
        web.post("/api/puan", rate_gallery_item),
        web.get("/api/kare", frame_request),
        web.get("/api/promptlar", list_prompts_request),
        web.get("/api/senaryolar", list_scenarios_request),
        web.post("/api/prompt", prompt_request),
        web.get("/api/onizleme", preview_request),
        web.get("/api/vr_oynatici", vr_player_request),
        web.get("/cikti/{yol:.+}", serve_output),
        web.get("/kapak/cikti/{yol:.+}", output_cover),
        web.get("/kapak/is/{is}/{dosya}", job_cover),
        web.get("/kapak/lora/{ad}", lora_cover),
        web.get("/sonkare/cikti/{yol:.+}", output_last_frame),
        web.get("/dosya/{is}/{dosya}", serve_file),
    ])
    ornek = FRONTEND / "static" / "ornek"
    if ornek.is_dir():
        app.router.add_static("/ornek", ornek)
    training_service.register_routes(app, sys.modules[__name__])
    video_routes.register_routes(app, sys.modules[__name__])
    segment_recovery.register_routes(app)
    twod_api.setup(app)  # 2D v2: /api/twod/*
    # Register explicit English v1 URLs after legacy feature modules; handlers and security are shared.
    register_v1_routes(app)
    # Optional typed read-only Core slice; same app security and state, no second server.
    register_core_system_overview(app, status_provider=status_snapshot)
    api_belgeleri.register_routes(app)
    # en sonda: diger GET yollari once eslesir; kalan her adres yeni arayuz (tek sayfa, /olustur, /kuyruk ...)
    app.router.add_get("/{yol:.*}", studio)

    async def start_application(a):
        close_orphaned_qwen()
        try:
            await asyncio.to_thread(reference_library.startup_maintenance)  # girdi gorselleri kutuphaneye, eski isimler takma ada
        except Exception as e:
            print("Kutuphane bakimi atlandi:", e)
        a["bosta"] = asyncio.create_task(stop_when_idle(a))
        a["onizleme"] = asyncio.create_task(listen_for_previews(a))
        a["sira"] = asyncio.create_task(run_queue(a))
        a["oto_sil"] = asyncio.create_task(auto_delete_loop(a))  # begenilmeyen ciktilar 1 gun sonra

    async def shutdown_application(a):
        a["bosta"].cancel()
        a["onizleme"].cancel()
        a["sira"].cancel()
        a["oto_sil"].cancel()
        close_translator()

    app.cleanup_ctx.append(audio_gallery.cover_maintenance)
    app.on_startup.append(start_application)
    app.on_cleanup.append(shutdown_application)
    return app


if __name__ == "__main__":
    main()

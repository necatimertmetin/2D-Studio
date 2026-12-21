"""Zincir Web'in sistem ve ayar uclari: ComfyUI kapat/yeniden, klasorde goster, site/PC yeniden baslatma ve kapatma,
parca/profil ayarlari, kutuphane ve Qwen ile etiketleme.
studio_server.py bolme 6c (2026-11-25), yalniz tasima. studio_server'i import etmez (studio_server __main__ olarak calisir)."""
import asyncio
import base64
import io
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil
from PIL import Image, ImageOps
from aiohttp import web

from server.power_policy import check_restart_confirmation
from studio_processes import schedule_backend_restart
from generation import engine as pipeline_engine
from media import references as reference_library
from generation.comfy import BEKCI_SURECI, COMFY_SURECI, restart_comfy_process, stop_processes
from core.state import (
    BOS_LATENT, GIRDILI_DUGUM, ISLER, IS_ADI, PROFILLER, PROFIL_ALANLARI, close_translator, resolve_output_path, durum, error_response,
    kut_ajan, kut_cpu_sabit, write_log, sira, yan,
)


async def stop_comfy_request(request):
    """Hizli mudahale (Qwen sohbetinden): bekci ve ComfyUI kapanir, VRAM/RAM bosalir. Siradaki bir is baslarken ComfyUI yeniden acilir;
    o an calisan is yarida kaldiysa sira onu bir kez basa alir."""
    write_log("ComfyUI elle kapatılıyor (Qwen sohbeti)...")
    if kut_ajan.get("durum") == "calisiyor" and kut_ajan.get("mod") == "cpu" and not sira and not kut_cpu_sabit["acik"]:  # calisan is varsa sira onu yeniden baslatir
        kut_ajan["gpuya_gec"] = True  # islemcideki Qwen sohbeti o adimi kesip GPU'da surdurur
    await asyncio.to_thread(stop_processes, BEKCI_SURECI)
    await asyncio.to_thread(stop_processes, *COMFY_SURECI)
    return web.json_response({"ok": True})


async def restart_comfy_request(request):
    write_log("ComfyUI yeniden başlatılıyor...")
    threading.Thread(target=restart_comfy_process, daemon=True).start()
    return web.json_response({"ok": True})


async def show_in_folder_request(req):
    """Ciktiyi Explorer'da secili olarak acar (perdedeki yolun yanindaki buton)."""
    if req.remote not in ("127.0.0.1", "::1"):
        return error_response("Klasör sadece bu PC'de açılabilir.", 403)
    g = await req.json()
    if "referans_id" in g:
        path = reference_library.valid_reference_path(g["referans_id"])
    elif g.get("is_"):
        path = (ISLER / g["is_"] / g.get("dosya", "")).resolve()
        if not IS_ADI.fullmatch(g["is_"]) or not path.is_relative_to(ISLER / g["is_"]) or not path.is_file():
            path = None
    else:
        path = resolve_output_path(g.get("yol", ""))
    if not path:
        return error_response("Dosya bulunamadı.", 404)
    subprocess.Popen(["explorer", f"/select,{path}"])
    return web.json_response({"ok": True})


def save_access_mode():
    """Simdiki erisim modunu (ZINCIR_ERISIM: local / public) bat'in okudugu dosyaya yazar; "min" ile acilan site ayni modda gelir."""
    mod = "public" if os.environ.get("ZINCIR_ERISIM", "local").strip().lower() in {"public", "paylasim"} else "local"
    (pipeline_engine.KOK / "user" / "zincir_erisim.txt").write_bytes(mod.encode("ascii") + b"\r\n")


async def restart_server_request(request):
    """Sadece bu sunucu yeniden acilir; ComfyUI ve bekci oldugu gibi calismaya devam eder (yeni kod yuklemek icin)."""
    return await restart_all_request(request, server_only=True)


_restart_pending = False


async def restart_all_request(request, server_only=False):
    """Restart native services without requiring a BAT parent."""
    global _restart_pending
    if _restart_pending:
        return error_response("Yeniden başlatma zaten planlandı.", 409)
    mode = "public" if os.environ.get("ZINCIR_ERISIM", "local").strip().lower() in {"public", "paylasim"} else "local"
    try:
        save_access_mode()
        schedule_backend_restart(pipeline_engine.KOK, pipeline_engine.PROJE, mode, os.getpid(), restart_comfy=not server_only)
    except (OSError, ValueError, RuntimeError, psutil.Error) as exc:
        return error_response(f"Yeniden başlatma hazırlanamadı: {exc}", 500)
    _restart_pending = True
    write_log("Web yeniden başlatılıyor..." if server_only else "Her şey yeniden başlatılıyor...")

    def yeniden():
        try:
            close_translator()
            if not server_only:
                stop_processes(BEKCI_SURECI)
                stop_processes(*COMFY_SURECI, "studio_cli.py", "zincir.py")
                time.sleep(2)
        finally:
            os._exit(0)

    asyncio.get_running_loop().call_later(0.5, lambda: threading.Thread(target=yeniden, daemon=True).start())
    return web.json_response({"ok": True})


async def shutdown_request(req):
    if req.remote not in ("127.0.0.1", "::1"):
        return error_response("Her şeyi kapatmak sadece bu PC'den yapılabilir.", 403)

    def stop_studio_processes():
        close_translator()
        stop_processes(BEKCI_SURECI)
        stop_processes(*COMFY_SURECI, "studio_cli.py", "zincir.py")
        os._exit(0)

    asyncio.get_running_loop().call_later(0.5, stop_studio_processes)
    return web.json_response({"ok": True})


# 1) /api/pc_hazirla tek kullanimlik jeton verir (basili tutma basladiginda), 2) /api/pc_yeniden jetonu ancak
# en az PC_TUT_SN sonra kabul eder (kisa dokunus gecmez), 3) komut hemen degil PC_GERI_SN sonra calisir, /api/pc_iptal durdurur.
# Acilista Zincir Web'in kendiliginden acilmasi icin sadece bir sonraki oturum acilisina ozel HKCU RunOnce kaydi yazilir (kalici degil).
PC_TUT_SN, PC_GERI_SN, PC_JETON_OMRU = 3.0, 20, 60
pc_jeton = {"v": None, "t": 0.0}
pc_planli = {"var": False}
RUNONCE_ANAHTAR = r"Software\Microsoft\Windows\CurrentVersion\RunOnce"


def pc_busy_reasons():
    nedenler = []
    if durum.get("calisiyor"):
        nedenler.append("Çalışan bir video işi var")
    if yan.get("calisiyor"):
        nedenler.append("Yan iş (düzenleme/ses/büyütme) çalışıyor")
    if sira:
        nedenler.append(f"Sırada {len(sira)} iş var")
    return nedenler


BASLANGIC_KISAYOL = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "Zincir Web.lnk"


def write_runonce(ekle):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUNONCE_ANAHTAR, 0, winreg.KEY_SET_VALUE) as k:
        if ekle:
            save_access_mode()  # PC acilinca soru sormadan (min) simdiki modda gelsin
            launcher = pipeline_engine.PROJE / "launcher" / "start-windows.vbs"
            if not launcher.is_file():
                raise OSError("2D Studio launcher bulunamadı")
            winreg.SetValueEx(k, "ZincirWeb", 0, winreg.REG_SZ, f'wscript.exe "{launcher}"')
        else:
            try:
                winreg.DeleteValue(k, "ZincirWeb")
            except FileNotFoundError:
                pass


async def prepare_pc_restart_request(request):
    pc_jeton.update(v=base64.urlsafe_b64encode(os.urandom(12)).decode(), t=time.time())
    return web.json_response({"jeton": pc_jeton["v"], "tut_sn": PC_TUT_SN, "mesgul": pc_busy_reasons(), "geri_sn": PC_GERI_SN})


async def restart_pc_request(req):
    g = await req.json()
    decision = check_restart_confirmation(
        expected_token=pc_jeton["v"],
        provided_token=g.get("jeton"),
        issued_at=pc_jeton["t"],
        now=time.time(),
        token_ttl=PC_JETON_OMRU,
        minimum_hold=PC_TUT_SN,
        already_scheduled=pc_planli["var"],
        busy=bool(pc_busy_reasons()),
        force=g.get("zorla") is True,
    )
    if decision.consume_token:
        pc_jeton["v"] = None  # tek kullanimlik, eski endpointle ayni sozlesme
    if not decision.allowed:
        return error_response(decision.message, 409)
    try:
        write_runonce(True)
    except OSError as e:
        return error_response(f"Açılışta 2D Studio launcher kaydı yazılamadı, PC yeniden BAŞLATILMADI: {e}", 500)
    # 2026-11-12: typeperf.exe kapanisi geciktirdi, kapanis asildi ve PC siyah ekranda kaldi; kapanistan once oldur
    subprocess.run(["taskkill", "/f", "/im", "typeperf.exe"], capture_output=True)
    r = subprocess.run(["shutdown", "/r", "/f", "/t", str(PC_GERI_SN), "/c", "Zincir Web: PC yeniden başlatılıyor"], capture_output=True, text=True)
    if r.returncode:
        write_runonce(False)
        return error_response(f"shutdown komutu başarısız: {(r.stderr or r.stdout).strip()}", 500)
    pc_planli["var"] = True
    write_log(f"PC {PC_GERI_SN} sn sonra yeniden başlatılacak (açılışta 2D Studio launcher açılır).")
    return web.json_response({"ok": True, "geri_sn": PC_GERI_SN})


async def cancel_pc_restart_request(request):
    subprocess.run(["shutdown", "/a"], capture_output=True)
    try:
        write_runonce(False)
    except OSError:
        pass
    pc_planli["var"] = False
    write_log("PC yeniden başlatma iptal edildi.")
    return web.json_response({"ok": True})


# sahne kitapligi: Senaryo sekmesindeki "Sahne kur" parcalari (mekan, kadin, olay...); telefon ve PC ayni listeyi gorsun
PARCALAR = pipeline_engine.KOK / "user" / "zincir_parcalar.json"
PARCA_VARSAYILAN = {
    "kamera": ["eye-level front view, medium-wide shot showing both full bodies, sharp focus", "eye-level side view, medium shot, sharp focus",
               "high-angle view from above, medium shot, sharp focus", "low-angle view, wide shot, sharp focus"],
    "mekan": ["Night, a luxury penthouse with floor-to-ceiling windows and blurred city lights behind.", "Morning in a bright modern kitchen.",
              "A cozy bedroom with fairy lights.", "A modern shower with dark slate tiles and warm light.", "A hotel room with a large white bed.",
              "A secluded sandy beach at golden hour, sea behind."],
    "kadin": ["A fit tanned adult woman with a sleek black bob haircut, a floral tattoo sleeve on her left arm, perky natural breasts and a round firm butt",
              "A curvy adult blonde woman with messy wavy hair and large natural breasts", "A slim adult brunette woman with long wet hair and natural breasts",
              "A curvy adult woman with long curly black hair, brown skin and large natural breasts", "A slim adult platinum blonde woman with a long ponytail",
              "A fit adult redhead woman with her hair in a messy bun"],
    "olay": ["is bent forward on her knees facing the camera while a tall muscular man stands behind her fucking her doggy style, his cock inside her, holding her wrists",
             "rides a muscular man in cowgirl position, squatting on top of him facing the camera, his cock inside her, her hands on his chest",
             "lies on her back with her legs wrapped around a muscular man who stands between her thighs fucking her missionary, his cock inside her, his hands gripping her hips",
             "kneels in front of a muscular man, his cock in her mouth, her lips wrapped tightly around the shaft, her hands on his thighs"],
    "isik": ["Warm amber lamp light from the side, realistic skin texture with sweat sheen.", "Soft daylight from a window, realistic skin texture.",
             "Golden sunset backlight, sand on skin, realistic skin texture.", "Dim warm light, glistening sweaty skin, realistic skin texture."],
}


def read_segments():
    d = json.loads(PARCALAR.read_text(encoding="utf-8")) if PARCALAR.exists() else {}
    return {k: d.get(k, v) for k, v in PARCA_VARSAYILAN.items()}


async def list_segments_request(request):
    return web.json_response(read_segments())


async def segment_request(req):
    g = await req.json()
    kat, metin = g.get("kat"), str(g.get("metin", "")).strip()
    if kat not in PARCA_VARSAYILAN or not metin or len(metin) > 500:
        return error_response("Geçersiz parça.", 400)
    d = read_segments()
    if g.get("sil"):
        d[kat] = [x for x in d[kat] if x != metin]
    elif metin not in d[kat]:
        d[kat].append(metin)
    PARCALAR.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return web.json_response(d)


def read_profiles():
    return json.loads(PROFILLER.read_text(encoding="utf-8")) if PROFILLER.exists() else {}


async def list_profiles_request(request):
    return web.json_response(read_profiles())


async def profile_request(req):
    """{ad, ayar} kaydeder; ayar yoksa o profili siler."""
    g = await req.json()
    name = str(g.get("ad", "")).strip()[:40]
    if not name:
        return error_response("Profil adı boş olamaz.")
    profiller = read_profiles()
    if g.get("ayar") is None:
        profiller.pop(name, None)
    else:
        try:
            profiller[name] = {k: tip(g["ayar"][k]) for k, tip in PROFIL_ALANLARI.items()}
        except (KeyError, TypeError, ValueError):
            return error_response("Profil ayarları eksik.")
    PROFILLER.write_text(json.dumps(profiller, ensure_ascii=False, indent=1), encoding="utf-8")
    return web.json_response(profiller)


def is_text_to_image(resim):
    """ComfyUI PNG'ye workflow'u yazar: bos latentten baslayan ve kaynak gorsel almayan is duz T2I'dir.
    Metadata'si silinmis ya da cevrilmis dosya T2I sayilmaz."""
    try:
        dugumler = [n["class_type"] for n in json.loads(resim.info.get("prompt", "")).values()]
    except (ValueError, TypeError, KeyError, AttributeError):
        return False
    return (any(BOS_LATENT.search(c) for c in dugumler)
            and not any(GIRDILI_DUGUM.search(c) and not re.search(r"loader", c, re.I) for c in dugumler))


KUTUPHANE_ID = reference_library.KUTUPHANE_ID


async def library_file(req):
    id_ = req.match_info["id"]
    if not KUTUPHANE_ID.fullmatch(id_) or not reference_library.reference_path(id_).is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(reference_library.reference_path(id_), headers={"Cache-Control": "max-age=86400"})


async def library_thumbnail_file(req):
    id_ = req.match_info["id"]
    k = await asyncio.to_thread(reference_library.reference_thumbnail, id_) if KUTUPHANE_ID.fullmatch(id_) else None
    if not k:
        raise web.HTTPNotFound()
    return web.FileResponse(k, headers={"Cache-Control": "max-age=86400"})


async def upload_library_reference(req):
    """multipart: gorsel (bir ya da daha çok), isteğe bağlı ad. Dönüş: eklenen id'ler."""
    form = await req.post()
    idler = []
    for alan in form.getall("gorsel", []):
        if not isinstance(alan, web.FileField):
            continue
        try:
            raw = Image.open(alan.file)
            t2i = is_text_to_image(raw)
            cikti_ = io.BytesIO()
            ImageOps.exif_transpose(raw).convert("RGB").save(cikti_, "PNG")
        except OSError:
            return error_response("Görsel açılamadı (HEIC ise JPG/PNG olarak seç).")
        name = str(form.get("ad") or alan.filename)
        id_ = await asyncio.to_thread(reference_library.add_reference, cikti_.getvalue(), name, "girdi")
        if t2i:
            await asyncio.to_thread(lambda: reference_library.update_reference(id_, t2i=True))
        idler.append(id_)
    if not idler:
        return error_response("Görsel gerekli.")
    return web.json_response({"idler": idler})

"""Zincir Web'in is sirasi: sira yurutme, sira isleri (SIRA_ISLERI), Yansıma (islemci yuvasi), Qwen/cevirici oturumu, onizleme.
studio_server.py bolme 4. adim (2026-11-25), yalniz tasima. studio_server'i import etmez (studio_server __main__ olarak calisir);
Qwen tarafindaki kut_is_bitti'yi studio_server baglar (zincir_sira.kut_is_bitti = ...)."""
from core.compatibility import legacy_parameters
import asyncio
import io
import json
import math
import re
import sys
import threading
import time
import urllib.parse
from pathlib import Path
from uuid import uuid4

import psutil
from aiohttp import ClientError, ClientSession, WSMsgType
from PIL import Image

from generation import music
from generation import engine as pipeline_engine
from generation import telemetry as uretim
from llm import photo_prompts as reference_prompts
from media import references as reference_library
from lora import training as training_service
from core import state as runtime_state
from core.krea_timing import count_characters, estimate_tokens
from generation.comfy import (
    BEKCI_SURECI, COMFY_SURECI, start_comfy_process, comfy_is_running, restart_comfy_process, start_job, prepare_krea, is_busy,
    run_interpolation, run_audio_job, record_audio_duration, estimate_audio_duration, stop_processes, start_background_job, background_job_segment,
)
from core.state import (
    BEKCI, CIKTI, DUZENLEME_SN, DUZEN_SERI, FOTO_CPU_RAM, ISLER, KAPAK, OTURUM_BOSTA_SN, SAHNE_NO, SIRA_DOSYA,
    SIRA_GIRDI, TASMA_SN, baslayanlar, close_translator, cevirici_kilit, write_output_metadata, durum, estimate_edit_time, relative_output_path, estimate_krea_image_time,
    kut_ajan, kut_cpu_sabit, write_log, oturum, save_scene_image, sira, yan, local_ip,
)

_CEVIRICI_YOL = str(pipeline_engine.PROJE / "comfy_nodes" / "prompt_translation")
if _CEVIRICI_YOL not in sys.path:  # studio_server de ekliyor; tek basina import edilince de calissin
    sys.path.insert(0, _CEVIRICI_YOL)
from translator import PromptTranslator  # noqa: E402


def notify_job_finished(x):
    """Qwen'in ekledigi is bitince sira_yurut cagirir; asil tanim studio_server'de (Qwen tarafi), oradan baglanir."""


def wait_for_gpu_session():
    """2026-12-08 kullanıcı: islemci yolu kaldirildi, Qwen/Gemma hep GPU'da. Acik GPU cevirici yoksa oturumu siraya koyar ve
    acilmasini bekler (thread'den cagrilir; oturum_calistir cevirici_kilit'i alacagi icin kilit disinda beklenir)."""
    if runtime_state.cevirici and runtime_state.cevirici.gpu and oturum["durum"] not in ("aciliyor", "kapaniyor") and not (oturum["durum"] == "acik" and oturum["bitir"]):
        return
    while oturum["durum"] == "kapaniyor" or (oturum["durum"] == "acik" and oturum["bitir"]):
        time.sleep(1)
    if oturum["durum"] is None:
        if not any(x["tur"] == "qwen" for x in sira):
            enqueue_job("qwen", "2D sohbeti (GPU, ComfyUI kapanır)", start_session)
        oturum.update(durum="sirada", hata=None)
    while oturum["durum"] != "acik":
        if oturum["durum"] is None:
            raise RuntimeError(oturum.get("hata") or "2D oturumu açılamadı.")
        time.sleep(1)
    oturum["son"] = time.time()


@legacy_parameters(is_="job")
def with_translator(job, bildirim="Prompt hazır", *, model_id=None):
    wait_for_gpu_session()
    with cevirici_kilit:
        start = time.time()
        if not (runtime_state.cevirici and runtime_state.cevirici.gpu):
            raise RuntimeError("2D GPU oturumu kapandı; yeniden dene.")
        c = runtime_state.cevirici
        previous = c.llm if model_id and model_id != c.llm else None
        try:
            if previous:
                c.close()
                c._start_server(model_id)
            result = job(c)
        finally:
            if previous:
                c.close()
                c._start_server(previous)
            runtime_state.cevirici_son = time.time()
        if bildirim and runtime_state.cevirici_son - start >= 20:  # kisa cevirilerde sayfa zaten acik, bildirim gurultu olur
            pipeline_engine.notify_phone(bildirim, f"Qwen {int(runtime_state.cevirici_son - start)} sn'de bitirdi.", f"http://{local_ip()}")
        return result


def run_session():
    try:
        # Bekci once kapanir, yoksa ComfyUI'i yeniden acar ya da "is sirasinda kapandi" bildirimi atar
        write_log("Qwen oturumu: bekçi ve ComfyUI kapanıyor...")
        stop_processes(BEKCI_SURECI)
        stop_processes(*COMFY_SURECI)
        if comfy_is_running():
            raise RuntimeError("ComfyUI hala calisiyor; GPU oturumu acilmadi.")
        time.sleep(3)  # surucu VRAM'i geri versin
        with cevirici_kilit:
            if runtime_state.cevirici:
                runtime_state.cevirici.close()
            runtime_state.cevirici = PromptTranslator(log=write_log, gpu=True, omni=True)
            runtime_state.cevirici._start_server()
            runtime_state.cevirici_son = time.time()
        oturum.update(durum="acik", son=time.time())
        write_log("Qwen GPU'da hazır.")
        pipeline_engine.notify_phone("2D hazır", "Sohbet ve sahnelere bölme GPU'da açık.", f"http://{local_ip()}")
        while not oturum["bitir"] and time.time() - max(oturum["son"], runtime_state.cevirici_son) < OTURUM_BOSTA_SN:
            time.sleep(2)
        if not oturum["bitir"]:
            write_log(f"Qwen {OTURUM_BOSTA_SN // 60} dk kullanılmadı, kapanıyor.")
    except (Exception, SystemExit) as e:
        oturum["hata"] = str(e) or type(e).__name__
        write_log(f"HATA: {oturum['hata']}")
    finally:
        oturum["durum"] = "kapaniyor"
        close_translator()  # suren bir sohbet varsa onu bekler
        try:
            start_comfy_process()  # baslatici bekciyi de acar
        except RuntimeError as e:
            write_log(f"HATA: {e}")
        oturum["durum"] = None


def start_session():
    oturum.update(durum="aciliyor", bitir=False, hata=None)
    threading.Thread(target=run_session, daemon=True).start()


async def listen_for_previews(_app):
    """ComfyUI onizlemeleri ve yurutme olaylarini ayni baglantidan alir."""
    async with ClientSession() as oturum:
        while True:
            try:
                adres = f"{pipeline_engine.SUNUCU.replace('http', 'ws')}/ws?clientId={pipeline_engine.ISTEMCI}"
                async with oturum.ws_connect(adres, heartbeat=30) as ws:
                    uretim.set_connection(True)
                    async for m in ws:
                        if m.type == WSMsgType.TEXT:
                            try:
                                uretim.record_event(json.loads(m.data))
                            except (ValueError, TypeError):
                                pass
                            continue
                        if m.type != WSMsgType.BINARY or len(m.data) < 8:
                            continue
                        kind = int.from_bytes(m.data[:4], "big")
                        if kind == 1:
                            runtime_state.son_onizleme = m.data[8:]
                        elif kind == 4:
                            runtime_state.son_onizleme = m.data[8 + int.from_bytes(m.data[4:8], "big"):]
                        else:
                            continue
                        runtime_state.onizleme_no += 1
            except (OSError, ClientError):
                pass
            finally:
                uretim.set_connection(False)
            await asyncio.sleep(5)


async def stop_when_idle(_app):
    while True:
        await asyncio.sleep(30)
        if runtime_state.cevirici and not oturum["durum"] and not kut_cpu_sabit["acik"]:  # GPU oturumunu oturum_calistir kapatir; islemcide sabitken elle kapanir
            await asyncio.to_thread(close_translator, 300)


async def run_queue(_app):
    while True:
        await asyncio.sleep(2)
        if runtime_state.calisan and not runtime_state.calisan.get("tasma_bildirildi") and overflow_seconds() >= TASMA_SN:
            await asyncio.to_thread(report_overflow, runtime_state.calisan)
        await run_cpu_queue()
        if not (sira or runtime_state.calisan) or await is_busy():
            continue
        if runtime_state.calisan:  # bitti ya da hata verdi
            finished_row = runtime_state.calisan
            if (finished_row.get("olcum_bas") is not None and not finished_row.get("cancel_requested")
                    and not finished_row.get("yarim") and not job_status(finished_row).get("hata")):
                from . import calibration
                try:
                    await asyncio.to_thread(calibration.record, finished_row,
                                            time.monotonic() - finished_row["olcum_bas"], finished_row.get("olcum_tahmin"))
                except (OSError, ValueError, TypeError) as exc:
                    write_log(f"Süre ölçümü kaydedilemedi: {exc}")
            if runtime_state.calisan.get("cancel_requested"):
                target = job_status(runtime_state.calisan)
                target.update(hata=None, durduruldu=True)
                runtime_state.son_durdurulan.update(id=runtime_state.calisan["id"], at=time.time())
            # ComfyUI is sirasinda kapandiysa (PC kapanisi, elle ya da bekci) is basa doner; ikinci kez olursa birakilir, yoksa bekci dongusu olur
            # 3D VR ComfyUI'siz: ComfyUI kapali diye bastan yapilmasin
            if (not runtime_state.calisan.get("takip") or runtime_state.calisan.get("draft_job")) and not runtime_state.calisan.get("cancel_requested") and runtime_state.calisan["tur"] not in ("sbs", "qwen", "foto") and not runtime_state.calisan.get("yarim") and not await asyncio.to_thread(comfy_is_running):
                from .recovery import completed_output
                recovered = await asyncio.to_thread(completed_output, runtime_state.calisan, CIKTI, ISLER)
                if recovered:
                    output, kind = recovered
                    target = durum if kind == "video" else yan
                    target.update(hata=None, sonuc=output)
                else:
                    sira.insert(0, dict(runtime_state.calisan, yarim=True))
            elif runtime_state.calisan.get("kut"):  # Qwen sohbetinin ekledigi is: video ciktisi Qwen'in ses ekleyebilecegi listeye yazilir
                try:
                    notify_job_finished(runtime_state.calisan)
                except Exception as e:
                    write_log(f"Qwen işinin çıktısı kaydedilemedi: {e}")
            if runtime_state.calisan.get("takip") and not any(x.get("takip") == runtime_state.calisan["takip"] for x in sira):
                x = runtime_state.calisan
                result = job_status(x)
                error = result["hata"]
                cikti = result.get("sonuc") if x["tur"] in ("duzenle", "muzik") else x["is_"]
                if x.get("cancel_requested"):
                    error = "Cancelled."
                if (x.get("batch") or x.get("draft_job")) and x["tur"] == "zincir" and not error:
                    folder = ISLER / x["is_"]
                    # is.json can be shortened by an early stop; the queued request is authoritative.
                    expected = len((x.get("ayar") or {}).get("parcalar") or [])
                    video = folder / f"{x['is_']}.mp4"
                    try:
                        complete = expected > 0 and video.is_file() and video.stat().st_size > 0 and all(
                            (folder / f"p{i:02d}" / "tamam").is_file()
                            and any((folder / f"p{i:02d}").glob("[0-9]*.png"))
                            for i in range(1, expected + 1)
                        )
                    except OSError:
                        complete = False
                    if not complete:
                        error = "Video incomplete or cancelled."
                if x.get("batch") and not cikti and not error:
                    error = "Production returned no output."
                write_tracking(x["takip"], cikti=cikti if not error else None, hata=error,
                          **({"state": "cancelled"} if x.get("cancel_requested") else {}))
            runtime_state.calisan = None
            save_queue()
        gpu_sira = [x for x in sira if not is_cpu_photo_job(x) and not x.get("recovery")]
        if gpu_sira:
            if runtime_state.cpu_calisan and (gpu_sira[0]["tur"] == "qwen" or gpu_sira[0].get("takip")):
                continue
            x = gpu_sira[0]
            if isinstance(x["yap"], dict) and x["yap"].get("ad") == "batch_prepare":
                if read_tracking(x["takip"]):
                    sira.remove(x)
                    save_queue()
                    continue
                try:
                    concrete = await _app["batch_prepare"](x)
                except (ValueError, TypeError, KeyError, OSError, RuntimeError) as exc:
                    if x in sira:
                        write_tracking(x["takip"], hata=str(exc))
                        sira.remove(x)
                        write_log(f"{x['baslik']}: {exc}")
                        save_queue()
                    continue
                if x in sira:
                    if concrete is None:
                        # A reordered dependent must not prevent its prerequisite from running.
                        sira.remove(x)
                        sira.append(x)
                    else:
                        sira[sira.index(x)] = concrete
                    save_queue()
                continue
            if x.get("takip") and (read_tracking(x["takip"]) or (x["son_zaman"] is not None and time.time() >= x["son_zaman"])):
                if not read_tracking(x["takip"]):
                    write_tracking(x["takip"], hata="Üretim başlamadan görev süresi doldu.")
                sira.remove(x)
                save_queue()
                continue
            if gpu_sira[0]["tut"] and time.time() - gpu_sira[0]["tut"] < DUZENLEME_SN:
                continue
            runtime_state.calisan = gpu_sira[0]
            sira.remove(runtime_state.calisan)
            save_queue()
            # Qwen'in RAM'i ComfyUI isiyle ayni anda cogu zaman yetmez; islemcide sohbet suruyorsa ve 6 GB bos RAM varsa dokunma
            # Yansıma isi Qwen'i kendisi acar/kapatir: arka arkaya iki foto isinde GPU'daki Qwen kapanmasin
            # Islemcide foto isi suruyorsa Qwen'i o kullaniyor: kapatilmaz (kilidi beklerken sira da dururdu)
            if runtime_state.calisan["tur"] != "foto" and not runtime_state.cpu_calisan and not (kut_ajan.get("durum") == "calisiyor" and kut_ajan.get("mod") == "cpu" and psutil.virtual_memory().available >= 6 * 2**30):
                await asyncio.to_thread(close_translator)
            # "Yeniden dene": is hatayla durursa sayfa bu kimlikle ayni tarifi siraya geri koyar (/api/yeniden_dene)
            if isinstance(runtime_state.calisan.get("yap"), dict):
                baslayanlar[runtime_state.calisan["id"]] = {k: v for k, v in runtime_state.calisan.items() if k in ("tur", "baslik", "yap", "prompt", "kapak", "is_", "ayar")}
                for previous in list(baslayanlar)[:-20]:
                    baslayanlar.pop(previous, None)
            try:
                from . import estimates
                try:
                    runtime_state.calisan["olcum_tahmin"] = (await asyncio.to_thread(estimates.estimate_queue_time, runtime_state.calisan))["sn"]
                except (OSError, ValueError, TypeError, KeyError):
                    runtime_state.calisan["olcum_tahmin"] = None
                runtime_state.calisan["olcum_bas"] = time.monotonic()
                runtime_state.calisan["baslat"]()
            except Exception as exc:
                row = runtime_state.calisan
                error = str(exc) or type(exc).__name__
                if row.get("takip"):
                    write_tracking(row["takip"], cikti=None, hata="Cancelled." if row.get("cancel_requested") else error,
                              **({"state": "cancelled"} if row.get("cancel_requested") else {}))
                target = job_status(row)
                target.update(hata=None if row.get("cancel_requested") else error, calisiyor=False,
                              durduruldu=bool(row.get("cancel_requested")), sira_id=row["id"])
                write_log(f"{row['baslik']}: " + ("İşlem durduruldu." if row.get("cancel_requested") else error))
                runtime_state.calisan = None
                save_queue()
                continue
            if isinstance(runtime_state.calisan.get("yap"), dict):
                (durum if str(runtime_state.calisan["yap"].get("ad", "")).startswith("zincir") else yan)["sira_id"] = runtime_state.calisan["id"]


def job_status(row):
    yap = row.get("yap") or {}
    return durum if row["tur"] == "zincir" or (isinstance(yap, dict) and yap.get("ad") in ("zincir_ses", "zincir_rife")) else yan


def is_cpu_photo_job(x):
    """Qwen'i islemcide calisacak Yansıma isi (kucuk is); buyugu GPU sirasinda Qwen'i GPU'da acar."""
    y = x["yap"]
    return x["tur"] == "foto" and isinstance(y, dict) and y.get("ad") == "foto_uret" and not is_gpu_photo_job(y.get("mod"), len(y.get("gorseller") or []))


async def run_cpu_queue():
    """Islemci foto isini GPU sirasindan bagimsiz baslatir: ComfyUI calisirken de bos RAM FOTO_CPU_RAM'i geciyorsa.
    RAM azsa ComfyUI bosalinca, bosta model tutan ComfyUI yeniden baslatilarak acilir."""
    if runtime_state.cpu_calisan and runtime_state.cpu_calisan.get("bitti"):
        runtime_state.cpu_calisan = None
        save_queue()
    if (runtime_state.calisan and runtime_state.calisan.get("takip")) or any(x.get("takip") for x in sira):
        return
    # GPU oturumu ya da GPU'daki foto isi Qwen'i tutuyor; LoRA egitimi RAM'i doldurur
    if runtime_state.cpu_calisan or oturum["durum"] or (runtime_state.cevirici and runtime_state.cevirici.gpu) or training_service.is_running():
        return
    x = next((x for x in sira if is_cpu_photo_job(x) and not x.get("recovery") and not x["tut"]), None)
    if not x:
        return
    if not runtime_state.cevirici and psutil.virtual_memory().available < FOTO_CPU_RAM:  # acik cevirici RAM'ini zaten almis
        if await is_busy():
            return
        write_log("Qwen için RAM yetmiyor, boşta duran ComfyUI yeniden başlatılıyor...")
        await asyncio.to_thread(restart_comfy_process)  # beklenir: bu arada GPU sirasi yeniden acilan ComfyUI'a is yollamasin
        if x not in sira:  # beklerken silindiyse
            return
    sira.remove(x)
    runtime_state.cpu_calisan = x
    save_queue()
    run_cpu_photo_job(x)


_ORTAK_PARAGRAF = ("Photo of ", "Only one ", "Raw unedited", "She has a narrow")


def prompt_title(prompt, n=60):
    """Turkce basligi olmayan yeni prompt icin kisa baslik (2026-12-01: Tekrarla/sira duzenlemesinde eski baslik kaliyor,
    kullanıcı karistiriyordu). Karakter promptlarindaki ortak giris paragraflari atlanir, "Main action:" varsa ondan sonrasi alinir."""
    paragraflar = [p.strip() for p in str(prompt).split("\n") if p.strip()]
    eylem = next((p.split("Main action:", 1)[1] for p in paragraflar if "Main action:" in p), None)
    selected = (eylem or next((p for p in paragraflar if not p.startswith(_ORTAK_PARAGRAF)),
                             paragraflar[0] if paragraflar else "")).strip()
    selected = selected.removeprefix("She is ").removeprefix("she ")
    return selected if len(selected) <= n else selected[:n].rsplit(" ", 1)[0] + "…"


@legacy_parameters(takip="tracking")
def tracking_path(tracking):
    if not re.fullmatch(r"[0-9a-f]{32}", tracking):
        raise ValueError("Geçersiz üretim kimliği.")
    return SIRA_DOSYA.parent / "zincir_twod_tasks" / "receipts" / f"{tracking}.json"


@legacy_parameters(takip="tracking")
def read_tracking(tracking):
    try:
        return json.loads(tracking_path(tracking).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


@legacy_parameters(takip="tracking")
def write_tracking(tracking, **sonuc):
    sonuc.setdefault("state", "failed" if sonuc.get("hata") or not sonuc.get("cikti") else "completed")
    path = tracking_path(tracking)
    path.parent.mkdir(parents=True, exist_ok=True)
    gecici = path.with_suffix(".tmp")
    gecici.write_text(json.dumps(sonuc, ensure_ascii=False), encoding="utf-8")
    gecici.replace(path)


def is_tracking(takip):
    return next((x for x in [runtime_state.calisan, *sira] if x and x.get("takip") == takip), None)


@legacy_parameters(takip="tracking")
def cancel_tracking(tracking, neden, *, duraklatildi=False):
    x = is_tracking(tracking)
    if (x is not None and x is runtime_state.calisan) or read_tracking(tracking):
        return
    write_tracking(tracking, hata=neden, duraklatildi=duraklatildi, state="paused" if duraklatildi else "cancelled")
    if x:
        sira.remove(x)
        save_queue()


def queue_options(record):
    """Adapt legacy metadata and tracking options to internal queue arguments."""
    names = {"kapak": "cover", "ayar": "settings", "takip": "tracking", "son_zaman": "deadline"}
    return {names.get(key, key): value for key, value in record.items()}


def enqueue_job(job_type, title, plan, prompt="", cover=None, job_name=None, settings=None, save=True, tracking=None, deadline=None, target=None, draft_job=False):
    """Enqueue a job and keep its legacy serialized record format."""
    if isinstance(plan, dict) and plan.get("ad") == "duzenle" and not plan.get("recovery_id"):
        plan = dict(plan, recovery_id=uuid4().hex)
    runtime_state.sira_no += 1
    (sira if target is None else target).append({"id": runtime_state.sira_no, "tur": job_type, "baslik": title[:80], "yap": plan, "baslat": get_queued_job(plan) if isinstance(plan, dict) else plan,
                 "prompt": prompt, "kapak": cover, "is_": job_name, "tut": None, "ayar": settings,
                 **({"takip": tracking, "son_zaman": deadline} if tracking else {}), **({"draft_job": True} if draft_job else {})})
    if save and target is None:
        save_queue()
    return runtime_state.sira_no


# Persisted plans use the original field names. Translate them only at dispatch.
LEGACY_PLAN_ARGUMENTS = {
    'ses': {
        "tarif": "description",
        "adim": "steps",
        "perde": "pitch_shift",
    },
    'duzenle': {
        "ek": "reference_image",
        "guc": "strength",
        "boyut": "aspect_ratio",
        "poz": "pose",
        "detay": "metadata",
        "ek2": "second_reference",
        "grup": "group_id",
        "sahne": "scene_id",
        "loralar": "loras",
        "bolgesel": "regions",
        "adim": "steps",
    },
    'foto_uret': {
        "gorseller": "images",
        "mod": "mode",
        "tetik": "trigger_word",
        "boyut": "aspect_ratio",
        "adet": "count",
        "not_en": "english_note",
        "not_tr": "turkish_note",
        "boyutlar": "sizes",
        "sac": "hair_mode",
        "zeka": "reasoning_mode",
    },
    'buyut': {
        "kaynak": "source",
        "olcek": "scale",
    },
    'sbs': {
        "kaynak": "source",
    },
    'zincir': {
        "klasor": "folder",
    },
    'zincir_rife': {
        "klasor": "folder",
    },
    'zincir_ses': {
        "klasor": "folder",
        "sesler": "audio_tracks",
        "adim": "steps",
        "perde": "pitch_shift",
    },
}


def get_queued_job(plan):
    kind = plan["ad"]
    if kind == "batch_prepare":
        return None
    aliases = LEGACY_PLAN_ARGUMENTS.get(kind, {})
    arguments = {aliases.get(key, key): value for key, value in plan.items() if key != "ad"}
    return lambda: SIRA_ISLERI[kind](**arguments)


def save_queue():
    # cpu_calisan da yazilir: site kapanirsa yarim kalan islemci foto isi sira acilinca yeniden baslar
    record_data = [{k: v for k, v in x.items() if k not in ("baslat", "bas", "parca", "bitti", "olcum_bas", "olcum_tahmin")}
             for x in [y for y in (runtime_state.cpu_calisan, runtime_state.calisan) if y] + sira if isinstance(x["yap"], dict)]
    running = {x["id"] for x in (runtime_state.cpu_calisan, runtime_state.calisan) if x}
    for row in record_data:
        row["queue_state"] = "running" if row["id"] in running else "queued"
    gecici = SIRA_DOSYA.with_suffix(".tmp")
    gecici.write_text(json.dumps(record_data, ensure_ascii=False, indent=1), encoding="utf-8")
    gecici.replace(SIRA_DOSYA)


def load_queue():
    """Kayitli sirayi geri alir (yarim kalan is basa gelir), artik kullanilmayan sira gorsellerini ve kapaklarini siler."""
    if SIRA_DOSYA.exists():
        rows = json.loads(SIRA_DOSYA.read_text(encoding="utf-8"))
        seen_ids, seen_tokens = set(), set()
        for x in rows:
            yap = x["yap"]
            if yap["ad"] not in SIRA_ISLERI and yap["ad"] != "batch_prepare":
                continue
            token = x.get("takip")
            if x["id"] in seen_ids or (token and (token in seen_tokens or read_tracking(token) is not None)):
                continue
            if x.get("cancel_requested"):
                if token:
                    write_tracking(token, cikti=None, hata="Cancelled.", state="cancelled")
                continue
            seen_ids.add(x["id"])
            if token:
                seen_tokens.add(token)
            if x.get("queue_state") == "running":
                from .recovery import completed_output
                result = completed_output(x, CIKTI, ISLER)
                if result:
                    output, kind = result
                    if kind in ("image", "audio"):
                        from core.state import read_output_metadata
                        path = CIKTI / output
                        if not read_output_metadata(path):
                            job = yap
                            info = (dict(job.get("detay") or {}) if kind == "image" else
                                    {"tur": "muzik", "title": job.get("title"), "en": job.get("description"),
                                     "lyrics": job.get("lyrics"), "model": job.get("model"),
                                     "seconds": job.get("seconds"), "bpm": job.get("bpm"), "key": job.get("key")})
                            write_output_metadata(path, info)
                    if token:
                        write_tracking(token, cikti=output, hata=None)
                    write_log(f"Kurtarma: {x['baslik']} çıktısı doğrulandı.")
                    continue
                x["recovery"] = {"state": "review", "reason": "Kesinti sonrası çıktı doğrulanamadı. Devam edebilir veya işi silebilirsin."}
            for record_data in (yap, yap.get("detay"), x.get("ayar")):
                if isinstance(record_data, dict):
                    for alan in ("boyut", "oran"):
                        if alan in record_data:
                            record_data[alan] = pipeline_engine.legacy_saved_ratio(record_data[alan])
            sira.append(dict(x, baslat=get_queued_job(yap), tut=None, queue_state="queued"))
        runtime_state.sira_no = max((x["id"] for x in rows), default=0)
        save_queue()
    tutulan = {Path(x["kapak"]).name for x in sira if x["kapak"]} | {x["yap"][k] for x in sira for k in ("png", "ek", "ek2") if x["yap"].get(k)} | {ad for x in sira for ad, _ in x["yap"].get("gorseller") or []}
    for p in [*(KAPAK / "sira").glob("*"), *SIRA_GIRDI.glob("*")]:
        if p.name not in tutulan:
            p.unlink()


def overflow_seconds():
    """Bekcinin gordugu, sampler'da VRAM'in RAM'e tasmasinin suresi; bekci kapaliysa panel eskir, 0."""
    panel = BEKCI / "watchdog_panel.json"
    try:
        if time.time() - panel.stat().st_mtime > 10:
            return 0
        return json.loads(panel.read_text(encoding="utf-8-sig")).get("tasma_sn", 0)
    except (OSError, ValueError):
        return 0


def report_overflow(x):
    """Sadece bildirir: boyutu kucultmek kaliteyi dusuruyordu, ComfyUI'i yeniden acmak da tasmayi gecirmiyordu."""
    x["tasma_bildirildi"] = True
    write_log(f"VRAM RAM'e taşıyor, iş yavaş sürecek: {x['baslik']}")
    y = x.get("yap")
    if isinstance(y, dict) and str(y.get("model") or "").startswith("krea"):  # Krea (t2i/i2i) hep tasiyor; kullanıcı telefona istemedi (2026-11-25)
        return
    pipeline_engine.notify_phone("VRAM taşıyor", f"{x['baslik']} yavaş sürecek.", f"http://{local_ip()}")


@legacy_parameters(ek="extra")
def queue_image(png, extra=""):
    """Siradaki isin gorseli diske yazilir ki site kapanip acilinca is kaybolmasin; dosya adini dondurur."""
    if png is None:
        return None
    name = f"{time.time_ns()}{extra}.png"
    (SIRA_GIRDI / name).write_bytes(png)
    return name


@legacy_parameters(yol="path")
def cover_url(path):
    if path.is_relative_to(ISLER):
        return f"/kapak/is/{path.parent.name}/{path.name}"
    return "/kapak/cikti/" + urllib.parse.quote(path.relative_to(CIKTI).as_posix())


def queue_cover(png):
    """Bellekteki gorselin (duzenleme, hareket aktarma) siradaki kucuk resmi; sirada kalmayanlar site acilirken silinir."""
    name = f"{time.time_ns()}.jpg"
    im = Image.open(io.BytesIO(png))
    im.thumbnail((320, 320))
    im.save(KAPAK / "sira" / name, quality=80)
    return f"/kapak/sira/{name}"


@legacy_parameters(klasor="folder")
def job_queue_info(folder):
    """Siradaki zincir isinin baslangic karesi, promptlarinin tamami ve ayarlari."""
    d = json.loads((folder / "is.json").read_text(encoding="utf-8"))
    hikaye = d.get("hikaye", "")
    parcalar = [f"Parça {i + 1}: {p['en']}" for i, p in enumerate(d["parcalar"]) if p["en"] != hikaye]
    start_time = folder / "baslangic.png"
    return {"prompt": "\n\n".join(x for x in (hikaye, *parcalar) if x), "kapak": cover_url(start_time) if start_time.exists() else None,
            "ayar": dict(d, tur="zincir")}


def enqueue_interpolation(video):
    video = Path(video)

    def run_background_work():
        yeni = pipeline_engine.interpolate_video_frames(video, log=write_log, on_progress=background_job_segment)
        write_output_metadata(yeni, {"tur": "rife", "kaynak": relative_output_path(video)})
        return relative_output_path(yeni)
    start_background_job("rife", run_background_work)


def enqueue_video_audio(video, description, model, steps, pitch_shift=0):
    video = Path(video)

    def run_background_work():
        start = time.time()

        yeni = pipeline_engine.add_video_audio(video, description, model, steps, log=write_log, pitch_shift=pitch_shift)
        write_output_metadata(yeni, {"tur": "ses", "model": model, "adim": steps, "perde": pitch_shift, "kaynak": video.relative_to(CIKTI).as_posix(), "tarif": description, "sure_sn": int(time.time() - start)})
        record_audio_duration(model, time.time() - start)
        return yeni.relative_to(CIKTI).as_posix()
    start_background_job("ses", run_background_work, estimate_audio_duration(model))


def enqueue_edit(png, reference_image, prompt, model, strength, aspect_ratio, pose, metadata, second_reference=None, group_id=None, scene_id=None, loras=None, seed=None, regions=None, steps=None, mp=None, shift=None, recovery_id=None):
    png, reference_image, second_reference = ((SIRA_GIRDI / x).read_bytes() if x else None for x in (png, reference_image, second_reference))

    def run_background_work():
        if model in pipeline_engine.KREA2EDIT or model in pipeline_engine.DUZENLE_MODELLER:
            lorali = list(loras or [])
            if regions:  # bolgesel LoRA'lar da RAM/yeniden baslatma kararina girsin
                lorali.extend((l["dosya"], l["guc"]) for x in pipeline_engine.get_regions(regions) for l in pipeline_engine.regional_loras(x))
            if regions or png is not None or prompt.strip():
                lorali = pipeline_engine.fixed_krea_lora(pipeline_engine.DUZENLE_MODELLER.get(model, {}), lorali)
            prepare_krea(model, lorali=json.dumps(sorted(map(list, lorali))) if lorali else False)
        start = time.time()
        r = pipeline_engine.edit_image(png, prompt, model, strength, log=write_log, boyut=aspect_ratio, ek_png=reference_image, loralar=[tuple(x) for x in loras] if loras else None, seed=seed, bolgesel=regions, adim=steps, mp=mp, shift=shift, recovery_id=recovery_id)
        path = "/".join(x for x in (r.get("subfolder"), r["filename"]) if x)
        record_data = dict(metadata, sure_sn=int(time.time() - start), seed=r.get("seed"), girdi_var=png is not None, ek_var=reference_image is not None)
        if png or reference_image:
            record_data["kaynak_refler"] = [reference_library.find_reference_id(girdi) for girdi in (png, reference_image) if girdi]
        if model in pipeline_engine.KREA2EDIT and png is not None:
            record_data["boyut"] = aspect_ratio
        write_output_metadata(CIKTI / path, record_data)
        try:  # kullanıcı (2026-11-25): Krea/k2e ciktisi kutuphanede "Uretilenler"de gorunsun (Qwen "Gorsel sec"); hardlink, disk kaplamaz
            reference_library.add_reference(None, "", "uretilen", kaynak_yol=CIKTI / path)
        except OSError as e:
            write_log(f"Çıktı kütüphaneye eklenemedi ({path}): {e}")
        if scene_id and SAHNE_NO.fullmatch(scene_id):  # "Onizleme uret": biten gorsel sahnenin ornek gorseli olur
            try:
                save_scene_image(scene_id, CIKTI / path)
            except OSError as e:
                write_log(f"Sahne görseli yazılamadı ({scene_id}): {e}")
        if group_id:
            DUZEN_SERI.setdefault(group_id, []).append(path)
            for previous in list(DUZEN_SERI)[:-5]:  # son 5 seri yeter
                DUZEN_SERI.pop(previous, None)
        return path
    metinden_krea = model == "krea" and png is None and not regions  # MP/adim'a gore olcum tablosu (2026-12-06)
    from .estimates import estimate_image_time
    start_background_job("duzenle", run_background_work, estimate_image_time({"model": model, "png": bool(png), "boyut": aspect_ratio,
                                              "mp": mp, "adim": steps, "prompt": prompt, "bolgesel": regions}))
    yan["grup"] = group_id


# Qwen foto basina islemcide ~45 sn, GPU'da 2-7 sn ama GPU'ya gecis (bekci + ComfyUI kapanir, Qwen acilir) 30-90 sn.
# 2026-11-29 kullanıcı: "Direkt uret" tek fotoda da GPU'da yazsin (islemci cok uzun suruyor); esik 1.
FOTO_GPU_ESIK = {"ayri": 1, "birlestir": 1}


@legacy_parameters(adet="count")
def is_gpu_photo_job(mode, count):
    return count >= FOTO_GPU_ESIK["birlestir" if mode == "birlestir" else "ayri"]


def start_photo_model_gpu():
    """Qwen GPU'da acilir: once bekci (yoksa ComfyUI'i geri acar), sonra ComfyUI kapanir. Zaten GPU'daysa dokunmaz."""
    with cevirici_kilit:
        if runtime_state.cevirici and runtime_state.cevirici.gpu:
            return
        write_log("Yansıma: Qwen GPU'da açılıyor (bekçi ve ComfyUI kapanıyor)...")
        stop_processes(BEKCI_SURECI)
        stop_processes(*COMFY_SURECI)
        time.sleep(3)  # surucu VRAM'i geri versin
        if runtime_state.cevirici:
            runtime_state.cevirici.close()
        runtime_state.cevirici = PromptTranslator(log=write_log, gpu=True)
        runtime_state.cevirici._start_server()
        runtime_state.cevirici_son = time.time()


def photo_prompts(gorseller, mod, tetik, not_en, not_tr, ilerle=None, hazir=None, atla=0, sac="stil", zeka="zeki", model_id=None):
    return with_translator(
        lambda c: _prepare_photo_prompts(c, gorseller, mod, tetik, not_en, not_tr, ilerle, hazir, atla, sac, zeka),
        None, model_id=model_id,
    )


@legacy_parameters(tetik="trigger", sac="hair", zeka="intelligence")
def _prepare_photo_prompts(c, images, mode, trigger, english_note, turkish_note, advance, ready, skip, hair, intelligence):
    """gorseller: [(bayt, rol)]. Birlestir tek prompt, ayri foto basina bir prompt; acik ceviriciyi kullanir. ([prompt], [hata]).
    hazir(prompt, i): her prompt yazilir yazilmaz cagrilir (islemci yolu: Krea, Qwen sonrakini yazarken GPU'da cizer).
    atla: yeniden baslayan iste promptu onceden yazilip Krea'si siraya girmis foto sayisi."""
    if mode == "birlestir" and len(images) > 1:
        if skip:
            return [], []
        if advance:
            advance(1, 1)
        p = reference_prompts.write_composite_prompt(c, images, trigger, english_note, turkish_note, hair, intelligence)
        if ready:
            ready(p, 1)
        return [p], []
    promptlar, hatalar = [], []
    for i, (bayt, _) in enumerate(images, 1):
        if i <= skip:
            continue
        if advance:
            advance(i, len(images))
        try:
            promptlar.append(reference_prompts.write_photo_prompt(c, bayt, trigger, english_note, turkish_note, hair, intelligence))
            if ready:
                ready(promptlar[-1], i)
        except (RuntimeError, OSError, ValueError) as e:
            hatalar.append(f"{i}. foto: {e}")
            write_log(f"Yansıma, {i}. foto yazılamadı: {e}")
    return promptlar, hatalar


@legacy_parameters(boyut="size")
def photo_size(size, sizes, i):
    """Ayri modda i. fotografin (1'den) kendi orani (sayfa en yakin hazir orani hesaplar, 2026-12-02); yoksa isin orani."""
    return sizes[i - 1] if sizes and 0 < i <= len(sizes) and sizes[i - 1] in pipeline_engine.BOYUTLAR else size


def image_bytes_ratio(bayt, yedek):
    """Gorselin en-boy oranina en yakin BOYUTLAR anahtari; okunamazsa yedek."""
    try:
        w, h = Image.open(io.BytesIO(bayt)).size
    except (OSError, ValueError):
        return yedek
    return min(pipeline_engine.BOYUTLAR, key=lambda b: abs(math.log(pipeline_engine.BOYUTLAR[b][0] / pipeline_engine.BOYUTLAR[b][1] * h / w)))


def legacy_photo_ratios(girdi, mode, boyut, sizes):
    """2026-12-02 oncesi siraya girmis foto isinde boyutlar yok (hep 3:4/dikey idi): oran kuyruktaki fotograflardan hesaplanir
    (sayfa kucultse de en-boy korunur). Birlestirde poz fotografi, yoksa ilki. (boyut, boyutlar) dondurur."""
    if sizes is not None:
        return boyut, sizes
    if mode == "birlestir" and len(girdi) > 1:
        kadraj = next((b for b, rol in girdi if rol == "poz"), girdi[0][0])
        return image_bytes_ratio(kadraj, boyut), None
    return boyut, [image_bytes_ratio(b, boyut) for b, _ in girdi]


def photo_cover(girdi, mode, i):
    """i. promptun (1'den) kaynak fotografinin sira kucuk resmi (2026-12-02, kullanıcı: sirada hangi fotodan oldugu gorunsun).
    Birlestirde poz fotografi, yoksa ilki. Thread'de cagrilabilir; okunamazsa None."""
    if mode == "birlestir" and len(girdi) > 1:
        bayt = next((b for b, rol in girdi if rol == "poz"), girdi[0][0])
    else:
        bayt = girdi[i - 1][0] if 0 < i <= len(girdi) else None
    try:
        return queue_cover(bayt) if bayt else None
    except (OSError, ValueError):
        return None


@legacy_parameters(boyut="size", adet="count")
def photo_krea_jobs(prompts, lora, size, count, tr, kapak=None):
    """Her prompt icin adet kadar Krea + kisi LoRA'si cizimi; /api/duzenle'nin kurdugu isin aynisi. Event loop'ta cagrilir.
    kapak: kaynak fotografin kucuk resmi; yalniz sirada gosterilir (is png'siz, metinden cizim kalir)."""
    # kisi LoRA'si istege bagli, ek LoRA'lar (realizm vb.) yanina (2026-12-10); eski islerde "ek" yok
    loralar = ([(lora["dosya"], lora["guc"])] if lora.get("dosya") else []) + [(a, gg) for a, gg in lora.get("ek") or []]
    from twod.presets import image_mp

    mp = lora.get("mp") or image_mp()  # istege bagli MP (2026-12-08): lora sozlugu her foto yolunda (hemen/islemci/GPU/kayitli is) tasindigi icin orada
    for p in prompts:
        if lora.get("fizik"):
            p = reference_prompts.add_appearance_details(p, lora.get("tetik", ""), lora["fizik"])  # "" = LoRA'siz, fizik eklenmez
        detay = {"tur": "duzenle", "model": "krea", "guc": None, "boyut": size, "tr": tr, "en": p,
                 "loralar": [{"dosya": a, "ad": a.removesuffix(".safetensors"), "guc": gg} for a, gg in loralar]}
        yap = {"ad": "duzenle", "png": None, "ek": None, "prompt": p, "model": "krea", "guc": 0.6, "boyut": size, "poz": False,
               "detay": detay, "loralar": loralar or None}
        if mp:
            detay["mp"] = yap["mp"] = mp
        grup = str(time.time_ns()) if count > 1 else None
        for n in range(1, count + 1):
            last = f" ({n}/{count})" if count > 1 else ""
            enqueue_job("duzenle", f"Görsel çiz{last} · {p}", dict(yap, detay=dict(detay), grup=grup), p, kapak, settings=dict(detay))


def run_cpu_photo_job(x):
    """cpu_sira_yurut'un baslattigi islemci foto isi: yan'a dokunmaz (GPU tarafi o sirada baska is yapabilir). Promptlar
    bitince Krea cizimleri GPU sirasina eklenir. Event loop'ta cagrilir."""
    y = x["yap"]
    dongu = asyncio.get_running_loop()
    x.update(bas=time.time(), parca=None, bitti=False)

    def report_progress(i, n):
        x["parca"] = [i, n]

    oran = [y["boyut"], y.get("boyutlar")]  # calis() fotograflari okuyunca eski islerde hesaplanir

    def add_photo_job(p, i, kapak):  # event loop'ta: Krea isi + ilerleme birlikte kaydedilir, restart'ta ayni foto tekrar yazilmaz
        photo_krea_jobs([p], y["lora"], photo_size(oran[0], oran[1], i), y["adet"], y.get("not_tr", ""), kapak)
        y["yazilan"] = i
        save_queue()

    def run_worker():
        try:
            girdi = [((SIRA_GIRDI / ad).read_bytes(), rol) for ad, rol in y["gorseller"]]
            oran[:] = legacy_photo_ratios(girdi, y["mod"], y["boyut"], y.get("boyutlar"))
            promptlar, hatalar = photo_prompts(girdi, y["mod"], y["tetik"], y.get("not_en", ""), y.get("not_tr", ""), report_progress,
                                                 lambda p, i: dongu.call_soon_threadsafe(add_photo_job, p, i, photo_cover(girdi, y["mod"], i)), y.get("yazilan", 0),
                                                 y.get("sac", "stil"), y.get("zeka", "zeki"))
            if promptlar:
                write_log(f"Yansıma (işlemci): {len(promptlar)} prompt yazıldı, Krea işleri yazıldıkça sıraya eklendi ({len(promptlar) * y['adet']}).")
            if hatalar:
                write_log(f"HATA: Yansıma (işlemci): {'; '.join(hatalar)}")
        except (Exception, SystemExit) as e:
            write_log(f"HATA: Yansıma (işlemci): {str(e) or type(e).__name__}")
            pipeline_engine.notify_phone("Yansıma durdu", (str(e) or type(e).__name__)[:200], f"http://{local_ip()}")
        finally:
            # Sirada baska islemci foto isi yoksa Qwen'in ~8 GB'i hemen birakilir: ComfyUI o sirada Krea cizebilir
            if not any(is_cpu_photo_job(s) for s in sira):
                with cevirici_kilit:
                    if runtime_state.cevirici and not runtime_state.cevirici.gpu:
                        runtime_state.cevirici.close()
                        runtime_state.cevirici = None
            x["bitti"] = True
    threading.Thread(target=run_worker, daemon=True).start()


def enqueue_photo_generation(images, mode, trigger_word, lora, aspect_ratio, count, english_note="", turkish_note="", sizes=None, hair_mode="stil", reasoning_mode="zeki", model_id=None):
    """Siradaki "Direkt uret": Qwen promptlari yazar, Krea cizimleri siranin sonuna eklenir (arka arkaya basilan foto isleri
    Krea'lardan once biter, GPU'daki Qwen aralarinda kapanmaz). Buyuk iste GPU, kucukte islemci."""
    dongu = asyncio.get_running_loop()
    girdi = [((SIRA_GIRDI / ad).read_bytes(), rol) for ad, rol in images]
    aspect_ratio, sizes = legacy_photo_ratios(girdi, mode, aspect_ratio, sizes)
    gpu = is_gpu_photo_job(mode, len(girdi))
    runtime_state.son_onizleme = None
    yan.update(tur="foto", calisiyor=True, hata=None, sonuc=None, tahmin_sn=None,
               bas=time.time(), parca=None, grup=None)
    prompt_bas = None

    def report_photo_progress(i, n):
        nonlocal prompt_bas
        yan["parca"] = [i, n]
        if i == 1:
            prompt_bas = time.time()
        else:
            gecen = time.time() - prompt_bas
            yan["tahmin_sn"] = prompt_bas - yan["bas"] + gecen / (i - 1) * n

    def run_worker():
        try:
            if gpu:
                start_photo_model_gpu()
            else:
                close_translator()  # onceki is GPU'da biraktiysa (sonraki foto isi silindiyse) islemciye gec
                if psutil.virtual_memory().available < 8.5 * 2**30:
                    write_log("Qwen için RAM yetmiyor, boşta duran ComfyUI yeniden başlatılıyor...")
                    restart_comfy_process()
            yazilan = []  # (prompt, foto no): her prompt kendi fotografinin oraniyla cizilir
            promptlar, hatalar = photo_prompts(girdi, mode, trigger_word, english_note, turkish_note, report_photo_progress, lambda p, i: yazilan.append((p, i)), sac=hair_mode, zeka=reasoning_mode, model_id=model_id)
            yan["tahmin_sn"] = None
            for p, i in yazilan:
                dongu.call_soon_threadsafe(photo_krea_jobs, [p], lora, photo_size(aspect_ratio, sizes, i), count, turkish_note, photo_cover(girdi, mode, i))
            if promptlar:
                write_log(f"Yansıma: {len(promptlar)} prompt yazıldı, {len(promptlar) * count} Krea işi sıraya eklendi.")
            if hatalar:
                yan["hata"] = "; ".join(hatalar)
        except (Exception, SystemExit) as e:
            yan["hata"] = str(e) or type(e).__name__
            write_log(f"HATA: {yan['hata']}")
        finally:
            sonraki = next((x for x in sira if x["tur"] != "qwen"), None)
            if runtime_state.cevirici and runtime_state.cevirici.gpu and not (sonraki and sonraki["tur"] == "foto"):
                close_translator()
                try:
                    start_comfy_process()  # baslatici bekciyi de acar
                except RuntimeError as e:
                    write_log(f"HATA: {e}")
            yan["calisiyor"] = False
    threading.Thread(target=run_worker, daemon=True).start()


def enqueue_upscale(source, scale=2):
    source = Path(source)

    def run_background_work():
        if source.suffix.lower() in (".mp4", ".webm"):
            yeni = pipeline_engine.upscale_video(source, log=write_log, on_progress=background_job_segment)
        else:
            r = pipeline_engine.upscale_image(source.read_bytes(), log=write_log, scale=scale)
            yeni = CIKTI / "/".join(x for x in (r.get("subfolder"), r["filename"]) if x)
        write_output_metadata(yeni, {"tur": "buyut", "kaynak": relative_output_path(source), "olcek": 2 if source.suffix.lower() in (".mp4", ".webm") else scale})
        return relative_output_path(yeni)
    start_background_job("buyut", run_background_work)


def enqueue_side_by_side(source):
    source = Path(source)

    def report_frame(i, n):
        # yan["parca"] bos kalir: sayfa her parca icin serit ciziyor, 300 kareye uygun degil; kalan sure tahmini yeter
        if i > 1:
            yan["tahmin_sn"] = (time.time() - yan["bas"]) / i * n

    def run_background_work():
        start = time.time()
        yeni = pipeline_engine.make_side_by_side_video(source, log=write_log, on_progress=report_frame)
        write_output_metadata(yeni, {"tur": "sbs", "kaynak": relative_output_path(source), "sure_sn": int(time.time() - start)})
        return relative_output_path(yeni)
    start_background_job("sbs", run_background_work, comfy=False)


SIRA_ISLERI = {
    "zincir": lambda folder: start_job(ISLER / folder),
    "zincir_rife": lambda folder: start_job(ISLER / folder, run_interpolation),
    "zincir_ses": lambda folder, audio_tracks, model, steps, pitch_shift=0: start_job(ISLER / folder, run_audio_job, audio_tracks, model, steps, pitch_shift),
    "rife": enqueue_interpolation,
    "ses": enqueue_video_audio,
    "duzenle": enqueue_edit,
    "muzik": music.run_queued_music,
    "buyut": enqueue_upscale,
    "foto_uret": enqueue_photo_generation,
    # Videodan senaryo (Qwen GPU'da); sira_yukle kur()'dan once calistigi icin burada
    "sbs": enqueue_side_by_side,
    # "qwen_kontrol" (cikti kontrolu) 2026-11-25'te kaldirildi; sira dosyasinda kalan eski kayit yuklenirken atlanir (sira_yukle)
}

"""Zincir Web'in ComfyUI tarafi: ComfyUI ac/kapat/yeniden, zincir isini calistirma, RIFE, ses, yan isler.
studio_server.py bolme 3. adim (2026-11-25), yalniz tasima. studio_server'i import etmez (studio_server __main__ olarak calisir)."""
from core.compatibility import legacy_parameters
import asyncio
import json
import math
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.request

import psutil
from studio_processes import start_comfy, start_watchdog

from generation import engine as pipeline_engine
from lora import training as training_service
from core import state as runtime_state
from core.state import (CIKTI, GIRDI, ISLER, close_translator, write_output_metadata, durum, kut_cpu, write_log, oturum, yan,
                          local_ip)


def comfy_is_running():
    try:
        pipeline_engine.request("/system_stats")
        return True
    except OSError:
        return False


def fetch_comfy_queue() -> bool | None:
    """ComfyUI'da (bu siteden ya da kendi arayuzunden) calisan ya da sirada bekleyen is var mi."""
    try:
        with urllib.request.urlopen(pipeline_engine.SUNUCU + "/queue", timeout=2) as r:
            k = json.loads(r.read())
    except OSError:
        return None
    return bool(k["queue_running"] or k["queue_pending"])



def is_comfy_job_queued():
    return bool(fetch_comfy_queue())

def has_running_job():
    return (durum["calisiyor"] or yan["calisiyor"] or oturum["durum"] in ("aciliyor", "acik", "kapaniyor") or kut_cpu["aktif"] > 0
            or training_service.is_running())  # egitimde ComfyUI kapali, sira beklesin


async def is_busy():
    return has_running_job() or await asyncio.to_thread(is_comfy_job_queued)


comfy_acilis = threading.Lock()  # yeniden baslat + devam ust uste gelince iki ComfyUI acilmasin


def start_background_worker(title, file, arg="", timeout=0):
    komut = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(pipeline_engine.PROJE / "sekme.ps1"),
             "-Baslik", title, "-Dosya", str(file)]
    if arg:
        komut.append(f"-Arg:{arg}")
    if timeout:
        komut.extend(["-Bekle", str(timeout)])
    return subprocess.Popen(komut, cwd=pipeline_engine.KOK, creationflags=subprocess.CREATE_NO_WINDOW)


def start_comfy_process():
    with comfy_acilis:
        if comfy_is_running():
            return
        runtime_state.son_krea = None
        # Bekci limitte ComfyUI'i kendisi yeniden acar; o daha port acmadan ikinci kopyayi baslatma ("port 8188 dolu")
        if any("main.py --reserve-vram" in " ".join(p.info["cmdline"] or []) for p in psutil.process_iter(["cmdline"])):
            write_log("ComfyUI açılıyor, bekleniyor...")
        else:
            write_log("ComfyUI kapalı, açılıyor (bekçi de açılır)...")
            start_watchdog(pipeline_engine.KOK)
            start_comfy(pipeline_engine.KOK)
        for _ in range(100):
            time.sleep(3)
            if comfy_is_running():
                write_log("ComfyUI hazır.")
                return
        raise RuntimeError("ComfyUI 5 dakikada açılmadı.")


def stop_processes(*isaretler):
    """Komut satirinda isaretlerden biri gecen surecleri alt surecleriyle birlikte kapatir."""
    targets = {}
    for p in psutil.process_iter(["cmdline", "name"]):
        cmd = " ".join(p.info["cmdline"] or [])
        # Kabuk, izledigi Python ya da PowerShell sureci bitince kendi kapanir.
        if (p.info["name"] or "").lower() == "cmd.exe":
            continue
        if p.pid != os.getpid() and any(i in cmd for i in isaretler):
            try:
                for c in p.children(recursive=True) + [p]:
                    targets[c.pid] = c
            except psutil.NoSuchProcess:
                pass
    for process in targets.values():
        try:
            process.kill()
        except psutil.NoSuchProcess:
            pass
    _, alive = psutil.wait_procs(list(targets.values()), timeout=10)
    if alive:
        raise RuntimeError("Surecler kapanmadi: " + ", ".join(str(p.pid) for p in alive))


# Bekci once kapanir, yoksa "ComfyUI is sirasinda kapandi" bildirimi atar
BEKCI_SURECI = "watchdog.ps1"
COMFY_SURECI = ("ComfyUI Baslat.bat", "main.py --reserve-vram")


@legacy_parameters(klasor="folder")
def keyframe_path(folder, i):
    return folder / f"anahtar_{i:02d}.png"


def prepare_keyframes(klasor, setting):
    """Anahtar kare acik isde eksik bitis karelerini orijinal baslangic gorselinden uretir (her kare oncesi ComfyUI temiz, krea_hazirla).
    Parca basina PNG listesi dondurur; onay bekleniyorsa None (is durur, kart seridinden Onayla ya da Yeniden uret)."""
    a, adet = setting["anahtar"], len(setting["parcalar"])
    image = klasor / "baslangic.png"
    if not image.exists():
        write_log("Anahtar kare: başlangıç görseli yok (metinden iş), anahtar karesiz devam.")
        return []
    uretilen = 0
    try:
        # dongu: kare uretilirken sayfadan "Yeniden uret" ile silinen kare de bu turda yeniden uretilir
        while eksik := [i for i in range(1, adet + 1) if not (klasor / f"p{i:02d}" / "tamam").exists() and not keyframe_path(klasor, i).exists()]:
            i = eksik[0]
            durum["anahtar"] = [uretilen + 1, uretilen + len(eksik)]
            prepare_krea(a["model"])
            pipeline_engine.start_watchdog_process()
            setting = json.loads((klasor / "is.json").read_text(encoding="utf-8"))  # tarif sayfadan degismis olabilir
            p = setting["parcalar"][i - 1]
            png = pipeline_engine.generate_keyframe(image.read_bytes(), pipeline_engine.keyframe_prompt(setting.get("sabit"), p.get("bitis"), p["en"]), a["model"],
                                      None, log=write_log)  # rastgele seed: "Yeniden uret" ayni kareyi vermesin
            keyframe_path(klasor, i).write_bytes(png)
            uretilen += 1
            write_log(f"Anahtar kare {i}/{adet} hazır.")
    finally:
        durum["anahtar"] = None
    if uretilen and a.get("onay", True):
        (klasor / "anahtar_onay").unlink(missing_ok=True)
    if a.get("onay", True) and not (klasor / "anahtar_onay").exists():
        write_log("Anahtar kareler hazır, onay bekleniyor (iş kartında Onayla ya da Yeniden üret).")
        pipeline_engine.notify_phone("Anahtar kareler hazır", "Kontrol edip onaylayınca video başlar.", f"http://{local_ip()}")
        return None
    if runtime_state.son_krea:  # Krea2 Edit'ten sonra ayni ComfyUI'da Wan calismaz (RAM); temiz ComfyUI
        write_log("Anahtar kareler bitti; Wan için ComfyUI yeniden başlatılıyor...")
        restart_comfy_process()
        pipeline_engine.start_watchdog_process()
        runtime_state.son_krea = None
    return [keyframe_path(klasor, i).read_bytes() if keyframe_path(klasor, i).exists() else None for i in range(1, adet + 1)]


@legacy_parameters(klasor="folder")
def run_job(folder):
    try:
        close_translator()  # Qwen'in RAM'i Wan'a kalsin
        start_comfy_process()
        pipeline_engine.start_watchdog_process()
        ayar = json.loads((folder / "is.json").read_text(encoding="utf-8"))
        image, bitis = folder / "baslangic.png", folder / "bitis.png"
        bitisler = None
        if ayar.get("anahtar"):
            bitisler = prepare_keyframes(folder, ayar)
            if bitisler is None:
                return
        svi_onceki = None
        previous = ISLER / ayar["devam_is"] if ayar.get("svi") and ayar.get("devam_is") else None
        if previous and (previous / "son.latent").exists():
            anchor = previous / "anchor.png" if (previous / "anchor.png").exists() else previous / "baslangic.png"
            if anchor.exists():
                svi_onceki = {"latent": previous / "son.latent", "anchor": anchor.read_bytes()}
                write_log(f"SVI: {previous.name} işinin son latent'inden devam (anchor {anchor.name})")
        elif previous:
            write_log(f"SVI: {previous.name} işinin son latent'i yok, son kareden başlanıyor")
        pipeline_engine.generate_pipeline(folder, [p["en"] for p in ayar["parcalar"]], ayar["sabit"] or None, ayar["sureler"],
                           image.read_bytes() if image.exists() else None, color_match=ayar["renk"], log=write_log,
                           model=ayar.get("model", "wan"), mp=ayar.get("mp"), seed=ayar.get("seed"), extra_loras=ayar.get("loralar"),
                           son_png=bitis.read_bytes() if bitis.exists() else None, oran=ayar.get("oran", "16:9"),
                           bitisler=bitisler or None, svi=bool(ayar.get("svi")), svi_onceki=svi_onceki, yeniden=retry_h3)
        n = 0  # "Burada bitir" ile erken bitirildiyse is bundan sonra sadece biten parcalar kadar sayilir (eksik gorunmesin)
        while n < len(ayar["parcalar"]) and (folder / f"p{n + 1:02d}" / "tamam").exists():
            n += 1
        if 0 < n < len(ayar["parcalar"]):
            ayar["parcalar"], ayar["sureler"] = ayar["parcalar"][:n], ayar["sureler"][:n]
            (folder / "is.json").write_text(json.dumps(ayar, ensure_ascii=False, indent=1), encoding="utf-8")
            write_log(f"Zincir {n} parçayla bitirildi.")
        interpolate_video(folder)  # kisa suruyor; her zincir videosu kendiliginden 60+ fps'e cikar
    except (Exception, SystemExit) as e:  # zincir hatalari sys.exit ile mesaj verir
        _pipeline_error(e)
    finally:
        durum["calisiyor"] = False
        publish_output()


def publish_output():
    """Biten isin videolari output/videolar'a (metadata'li, tek kopya); arka planda, isi bekletmez."""
    threading.Thread(target=pipeline_engine.publish_videos, daemon=True).start()


def retry_h3():
    """H3 her asamadan once temiz ComfyUI ister (TE 32B ve 22.9 GB model ayni RAM'e sigmiyor); bekci de yeniden acilir."""
    write_log("Planlı yeniden başlatma (H3 aşama geçişi, normal): ComfyUI ve bekçi kapatılıp açılıyor")
    restart_comfy_process()
    pipeline_engine.start_watchdog_process()
    # "h3": son asama (cozme) restartsiz bittigi icin ComfyUI'da H3 VAE kalir; sonraki Krea krea_hazirla'da temiz ComfyUI ister
    # (2026-12-07: H3 sonrasi Krea 6MP'de VRAM 6 GB usable, 7 GB offload, cok yavasladi)
    runtime_state.son_krea = "h3"


RIFE_PARCA = 240  # RIFE dilimi (kaynak kare): 10 sn 24 fps; 0.68 MP x3 ara kareyle RAM'e rahat sigiyor


@legacy_parameters(klasor="folder")
def interpolate_video(folder):
    """Zincir videosunu ComfyUI'daki RIFE ile ara kare ekleyerek 60 fps'i gecen en kucuk katina cikarir (16 -> 64, 24 -> 72; sure ayni kalir)."""
    carpan = math.ceil(60 / job_fps(folder))
    fps = job_fps(folder) * carpan
    name = folder.name
    write_log(f"RIFE: {fps} fps hazırlanıyor...")
    # Uzun video tek seferde RAM'i dolduruyor (1 dk 0.68 MP: bekci kesti, 2026-12-07). Video RIFE_PARCA karelik dilimlere
    # bolunur, dilimler 1 kare ortusur (sonrakinin ilk cikti karesi atilir), sonda birlestirilip asil ses eklenir.
    source = folder / f"{name}.mp4"
    n = int(subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries", "stream=nb_read_packets",
                            "-of", "csv=p=0", str(source)], capture_output=True, text=True, check=True).stdout.strip())
    gecici = folder / "_rife"
    gecici.mkdir(exist_ok=True)
    dilimler = []
    start = 0
    while start < n - 1 or not dilimler:
        last = min(start + RIFE_PARCA, n - 1)
        if len(dilimler) or last < n - 1:
            write_log(f"RIFE dilim {len(dilimler) + 1}: kare {start}-{last}/{n - 1}")
        part = gecici / f"g{len(dilimler):02d}.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(source), "-an", "-vf", f"select='between(n\\,{start}\\,{last})',setpts=N/FRAME_RATE/TB",
                        "-c:v", "libx264", "-crf", "10", "-preset", "fast", "-pix_fmt", "yuv420p", str(part)], check=True)
        video = pipeline_engine.upload_image_file(part.read_bytes(), f"{name}_rife{len(dilimler):02d}.mp4")
        output = pipeline_engine.submit_and_wait({
            "1": {"class_type": "LoadVideo", "inputs": {"file": video}},
            "2": {"class_type": "GetVideoComponents", "inputs": {"video": ["1", 0]}},
            "3": {"class_type": "FrameInterpolationModelLoader", "inputs": {"model_name": "rife_v4.26.safetensors"}},
            "4": {"class_type": "FrameInterpolate", "inputs": {"interp_model": ["3", 0], "images": ["2", 0], "multiplier": carpan}},
            "5": {"class_type": "CreateVideo", "inputs": {"images": ["4", 0], "fps": fps, "bit_depth": "auto", "color_space": "sRGB", "codec": "none"}},
            "6": {"class_type": "SaveVideo", "inputs": {"video": ["5", 0], "filename_prefix": f"video/zincir/{name}_rife{len(dilimler):02d}",
                                                         "format": "auto", "format.codec": "auto", "codec": "auto"}},
        })
        info = output["6"]["images"][0]
        target = gecici / f"r{len(dilimler):02d}.mp4"
        target.write_bytes(pipeline_engine.download_file(info))
        (CIKTI / info["subfolder"] / info["filename"]).unlink(missing_ok=True)
        (GIRDI / video).unlink(missing_ok=True)
        dilimler.append(target)
        start = last
        if last >= n - 1:
            break
    # birlestir: 2. dilimden itibaren ilk kare (oncekinin son karesi) atilir; ses asil videodan
    girdiler = [a for d in dilimler for a in ("-i", str(d))]
    filtre = "".join(f"[{i}:v]{'trim=start_frame=1,' if i else ''}setpts=PTS-STARTPTS[v{i}];" for i in range(len(dilimler)))
    filtre += "".join(f"[v{i}]" for i in range(len(dilimler))) + f"concat=n={len(dilimler)}:v=1:a=0[v]"
    target = folder / f"{name}_{fps}fps.mp4"
    temporary_target = folder / f".{name}_{fps}fps.partial.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *girdiler, "-i", str(source), "-filter_complex", filtre,
                    "-map", "[v]", "-map", f"{len(dilimler)}:a?", "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
                    "-c:a", "copy", "-r", str(fps), str(temporary_target)], check=True)
    temporary_target.replace(target)
    shutil.rmtree(gecici, ignore_errors=True)
    write_log(f"RIFE: {fps} fps hazır.")


def _pipeline_error(error):
    from core import state
    if state.calisan and state.calisan.get("cancel_requested"):
        durum.update(hata=None, durduruldu=True)
        write_log("İşlem kullanıcı tarafından durduruldu.")
    else:
        durum["hata"] = str(error) or type(error).__name__
        write_log(f"HATA: {durum['hata']}")


@legacy_parameters(klasor="folder")
def run_interpolation(folder):
    """Eski, akicilastirilmamis zincir videolari icin elle."""
    try:
        start_comfy_process()
        interpolate_video(folder)
    except (Exception, SystemExit) as e:
        _pipeline_error(e)
    finally:
        durum["calisiyor"] = False
        publish_output()


SES_SURE_DOSYA = pipeline_engine.KOK / "user" / "zincir_ses_sureleri.json"
SES_VARSAYILAN_SN = {"mmaudio": 50, "mmaudio_nsfw": 50}  # ilk tahmin


def estimate_audio_duration(model):
    """Ayni ses modelinin son denemelerinin ortanca suresi (sn); kayit yoksa varsayilan."""
    try:
        durations = json.loads(SES_SURE_DOSYA.read_text(encoding="utf-8")).get(model, [])
    except (OSError, ValueError):
        durations = []
    return sorted(durations)[len(durations) // 2] if durations else SES_VARSAYILAN_SN.get(model, 120)


def record_audio_duration(model, seconds):
    try:
        data = json.loads(SES_SURE_DOSYA.read_text(encoding="utf-8")) if SES_SURE_DOSYA.exists() else {}
    except (OSError, ValueError):
        data = {}
    data[model] = (data.get(model, []) + [int(seconds)])[-7:]
    SES_SURE_DOSYA.write_text(json.dumps(data), encoding="utf-8")


def record_duration(seconds):
    seconds = int(seconds)
    return f"{seconds // 60} dk {seconds % 60} sn" if seconds >= 60 else f"{seconds} sn"


@legacy_parameters(klasor="folder", adim="step")
def run_audio_job(folder, audio_tracks, model, step, perde=0):
    start = time.time()
    try:
        write_log(f"Ses ({model}): tahmini süre ~{record_duration(estimate_audio_duration(model))} (son denemelerin ortancası)")
        close_translator()
        start_comfy_process()
        ayar = json.loads((folder / "is.json").read_text(encoding="utf-8"))

        target = pipeline_engine.add_pipeline_audio(folder, [p["en"] for p in ayar["parcalar"]], ayar["sabit"], audio_tracks, job_fps(folder), model, step,
                                       log=write_log, pitch_shift=perde)
        write_output_metadata(target, {"tur": "ses", "model": model, "adim": step, "sesler": audio_tracks, "perde": perde, "sure_sn": int(time.time() - start)})
        record_audio_duration(model, time.time() - start)
        write_log(f"Ses ({model}) bitti: {record_duration(time.time() - start)}")
    except (Exception, SystemExit) as e:
        _pipeline_error(e)
    finally:
        durum["calisiyor"] = False
        publish_output()


@legacy_parameters(is_="job")
def run_background_job(job, comfy=True):
    """is_ ComfyUI ciktisi uretir ve output altindaki yolunu dondurur; comfy=False: ComfyUI'siz is (3D SBS)."""
    try:
        close_translator()
        if comfy:
            start_comfy_process()
            pipeline_engine.start_watchdog_process()
        yan["sonuc"] = job()
    except (Exception, SystemExit) as e:
        from core import state
        if state.calisan and state.calisan.get("cancel_requested"):
            yan.update(hata=None, durduruldu=True)
            write_log("İşlem kullanıcı tarafından durduruldu.")
        else:
            yan["hata"] = str(e) or type(e).__name__
            write_log(f"HATA: {yan['hata']}")
    finally:
        yan["calisiyor"] = False
        publish_output()


@legacy_parameters(tur="kind", is_="job")
def start_background_job(kind, job, tahmin_sn=None, comfy=True):
    runtime_state.son_onizleme = None
    yan.update(tur=kind, calisiyor=True, hata=None, durduruldu=False, sonuc=None, tahmin_sn=tahmin_sn, bas=time.time(), parca=None, grup=None)
    threading.Thread(target=run_background_job, args=(job, comfy), daemon=True).start()


def background_job_segment(i, n):
    """Biten parcalarin ortalamasindan toplam sure tahmini; ilk parcada sayfa bekcinin tahminini kullanir."""
    yan["parca"] = [i, n]
    if i > 1:
        yan["tahmin_sn"] = (time.time() - yan["bas"]) / (i - 1) * n


@legacy_parameters(klasor="folder")
def job_fps(folder):
    return pipeline_engine.model_fps(json.loads((folder / "is.json").read_text(encoding="utf-8")).get("model", "wan"))


def summarize_job(ad):
    klasor = ISLER / ad
    ayar = json.loads((klasor / "is.json").read_text(encoding="utf-8"))
    adet = len(ayar["parcalar"])
    fps = pipeline_engine.model_fps(ayar.get("model", "wan"))
    return {
        "ad": ad, "adet": adet, "toplam_sn": sum(ayar["sureler"]),
        "ilk": ayar["parcalar"][0]["tr"] or ayar["parcalar"][0]["en"],
        "biten": [i for i in range(1, adet + 1) if (klasor / f"p{i:02d}" / "tamam").exists()],
        "video": (klasor / f"{ad}.mp4").exists(),
        "taban_fps": fps, "model": ayar.get("model", "wan"),
        "mp": ayar.get("mp"),
        "oran": pipeline_engine.legacy_saved_ratio(ayar.get("oran")) if not (klasor / "baslangic.png").exists() else "kaynak",
        "fps": sorted(int(m[1]) for p in klasor.glob(f"{ad}_*fps.mp4") if (m := re.fullmatch(rf"{ad}_(\d+)fps\.mp4", p.name))),
        "sesler": sorted(int(m[1]) for p in klasor.glob(f"{ad}_ses*.mp4") if (m := re.fullmatch(rf"{ad}_ses(\d+)\.mp4", p.name))),
        "prompt": (ayar.get("hikaye") or "").strip(),
        "en": "\n\n".join(x for x in (*(p["en"] for p in ayar["parcalar"]), ayar.get("sabit", "")) if x),
        # ses denemesinin tarifleri (eski denemelerde kayit yok)
        "ses_tarif": {int(m[1]): json.loads(p.read_text(encoding="utf-8"))["sesler"] for p in klasor.glob(f"{ad}_ses*.zincir.json")
                      if (m := re.fullmatch(rf"{ad}_ses(\d+)\.zincir\.json", p.name))},
        # anahtar kare: kareler {no: surum (mtime, onbellek kirmak icin)}, pozlar parca basina bitis tarifi, onay verildi mi
        "anahtar": ayar.get("anahtar") and {
            "model": ayar["anahtar"]["model"], "onay_gerek": ayar["anahtar"].get("onay", True), "onay": (klasor / "anahtar_onay").exists(),
            "kareler": {i: int(keyframe_path(klasor, i).stat().st_mtime) for i in range(1, adet + 1) if keyframe_path(klasor, i).exists()},
            "pozlar": [p.get("bitis", "") for p in ayar["parcalar"]]},
    }


@legacy_parameters(hedef="target")
def start_job(klasor, target=run_job, *args):
    runtime_state.son_onizleme = None
    baslangicta_biten = [int(p.parent.name[1:]) for p in klasor.glob("p[0-9][0-9]/tamam")]
    durum.update(klasor=klasor.name, calisiyor=True, hata=None, durduruldu=False, log=[], bas=time.time(),
                 baslangicta_biten=baslangicta_biten)
    threading.Thread(target=target, args=(klasor, *args), daemon=True).start()


KREA_AYNI_LORA_BOS_GB = 14  # ayni LoRA'li Krea'da restart atlamak icin en az bu kadar bos RAM (2. iste comfy 14 -> 28 GB olcumu)


@legacy_parameters(tur="kind")
def prepare_krea(kind, lorali=False):
    """Krea'nin baska bir turu yukluyse ya da Krea2 Edit ust uste calisacaksa ComfyUI'i yeniden baslatir (son_krea aciklamasi).
    k2e ikinci iste de comfy RAM ~28.7 GB, commit %92-94 (/free bosaltmiyor, 2026-11-05 olcum).
    Ek LoRA'li Krea da ayni: 2. iste comfy 14 -> 28 GB, bos RAM 0, bekci kapatti (2026-11-14 loglari); LoRA'li iste ya da LoRA'li isten sonra da yeniden baslar."""
    if runtime_state.son_krea and (runtime_state.son_krea != kind or kind in pipeline_engine.KREA2EDIT or lorali or runtime_state.son_krea_lorali):
        # ayni model + ayni LoRA seti ust uste gelirse ve bos RAM yeterliyse restart atlanir
        empty = psutil.virtual_memory().available / 2**30
        if lorali and lorali == runtime_state.son_krea_lorali and kind == runtime_state.son_krea and kind not in pipeline_engine.KREA2EDIT and empty >= KREA_AYNI_LORA_BOS_GB:
            write_log(f"Krea aynı LoRA seti, boş RAM {empty:.1f} GB: yeniden başlatma atlandı (deneme)")
        else:
            write_log(f"Krea hazırlanıyor ({runtime_state.son_krea} -> {kind}{' + LoRA' if lorali else ''}, boş RAM {empty:.1f} GB): RAM dolmasın diye ComfyUI yeniden başlatılıyor...")
            restart_comfy_process()
    runtime_state.son_krea, runtime_state.son_krea_lorali = kind, lorali


def restart_comfy_process():
    stop_processes(BEKCI_SURECI)
    stop_processes(*COMFY_SURECI)
    time.sleep(2)
    try:
        start_comfy_process()
    except RuntimeError as e:
        write_log(f"HATA: {e}")

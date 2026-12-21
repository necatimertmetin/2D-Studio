"""MiniMax H3 (10Eros Max v1.0 int8 HQ) parca uretimi (2026-12-07, maintenance/h3_eros_testi.py "v1" recetesi).

Bir parca uc asamada (TE 32B + 22.9 GB model ayni RAM'e sigmiyor). Asama 1 oncesi ComfyUI restart, 1->2 arasi restart yerine
POST /free (bos RAM yetmezse restart), 2->3 arasi hicbir sey (2026-12-07 A/B, maintenance/h3_ab.py: 0.4 MP 294 -> 239 sn):
  1) Qwen3-VL Q2 TE + video VAE: prompt + ilk kare (ya da onceki parcanin son 22 karesi) -> kosul diske (H3KosulKaydet)
  2) Eros v1 int8, euler 8, shift 12/3, LoRA yok -> latent diske
  3) Video + ses VAE ile cozme -> SaveImage (zincir.SAVE_NODE_ID) + SaveAudio (zincir.SES_NODE_ID): Wan yoluyla ayni cikti
Kosul/latent diskte kalir: coken parca yeniden calisirsa biten asamalar atlanir.
Sinirlar (2026-12-07 olcum, RX 9070 XT 16 GB + 31 GB RAM): 0.4 MP 10 sn, 0.68 MP 6.6 sn, 1 MP 5 sn, 1.3 MP 5 sn calisti;
1 MP 10 sn bekci kesti, 1.6 MP 5 sn PC'yi cokertti.
"""
import hashlib
import json
import urllib.request
import subprocess
import tempfile
import time
from io import BytesIO
from pathlib import Path

import psutil
from PIL import Image

from generation import engine as pipeline_engine
from generation.model_files import missing_models

FPS = 24
DEVAM_KARE = 22  # 17k+5: onceki parcanin son 22 karesi yeni parcanin basina sabitlenir, birlestirmede atilir
UNET = "10Eros_Max_8stepTurbo_v1.0_hybrid-int8_HQ.safetensors"
UNETS = {
    "int8": UNET,
    "learned_hq": "10Eros_Max_8stepTurbo_v1.0_hybrid_activation_learned_HQ.safetensors",
}
DEFAULT_UNET = "learned_hq"
TE = "qwen3vl_32b_minimax_h3-Q2_K_M.gguf"
VAE = "minimax_h3_video_vae_fp16.safetensors"
SES_VAE = "minimax_h3_audio_vae_fp32.safetensors"
ADIM, SAMPLER, SHIFT = 8, "euler", (12.0, 3.0)
KOSUL = pipeline_engine.KOK / "user" / "kosul"
SPECS = pipeline_engine.KOK / "user" / "h3_specs.jsonl"  # her parca uretiminin olcumu (Specs sekmesi); satir basina bir JSON
VARSAYILAN_MP = 0.6


def available_options():
    return {"varsayilan": VARSAYILAN_MP}


def frame_dimensions(w, h, mp):
    olcek = (mp * 1_000_000 / (w * h)) ** 0.5
    return max(32, round(w * olcek / 32) * 32), max(32, round(h * olcek / 32) * 32)


def frame_count(seconds):
    k = max(5, round(seconds * FPS))
    return 5 + -(-(k - 5) // 17) * 17  # 17k+5'e yukari


def select_unet(settings=None):
    selection = (settings or {}).get("unet", DEFAULT_UNET)
    if not isinstance(selection, str) or selection not in UNETS:
        raise ValueError(f"Bilinmeyen H3 ağırlığı: {selection}")
    return UNETS[selection]


def missing_files(registered=None, *, settings=None):
    gerek = [("diffusion_models", select_unet(settings)), ("text_encoders", TE), ("vae", VAE), ("vae", SES_VAE)]
    return [name for _, name in missing_models(pipeline_engine.KOK, gerek, pipeline_engine.SUNUCU, registered)]


def _stage_one(prompt, width, height, length, conditioning_name, frame_name=None, continuation=None, audio_reference=None, audio_method="ref2va", additional_images=(), last_frame_name=None):
    wf = {"clip": {"class_type": "CLIPLoaderGGUF", "inputs": {"clip_name": TE, "type": "minimax"}},
          "vae": {"class_type": "VAELoader", "inputs": {"vae_name": VAE}}}
    i2v = {"clip": ["clip", 0], "vae": ["vae", 0], "prompt": prompt, "width": width, "height": height, "length": length}
    referanslar = [(ad, ek) for ad, ek in additional_images if ek["rol"] == "referans"]
    if referanslar or (audio_reference and audio_method != "kilavuz"):  # ref2va: ses referansi <Audio 1> (deneme 2026-12-08); ilk kare AddGuide ile, ref2va'da first_frame yok
        if audio_reference and audio_method != "kilavuz":
            wf["svae"] = {"class_type": "VAELoader", "inputs": {"vae_name": SES_VAE}}
            wf["sref"] = {"class_type": "LoadAudio", "inputs": {"audio": audio_reference}}
            i2v.update({"audio_vae": ["svae", 0], "ref_audios.ref_audio_1": ["sref", 0]})
        if referanslar:
            i2v["ref_image_size"] = "match"
            i2v["ref_images.ref_image_1"] = ["img", 0]
            for n, (ad, _) in enumerate(referanslar, 2):
                dugum = f"referans{n}"
                wf[dugum] = {"class_type": "LoadImage", "inputs": {"image": ad}}
                i2v[f"ref_images.ref_image_{n}"] = [dugum, 0]
        wf["i2v"] = {"class_type": "MiniMaxH3ReferenceToVideo", "inputs": i2v}
        kosul = ["i2v", 0]
        if frame_name:
            wf["img"] = {"class_type": "LoadImage", "inputs": {"image": frame_name}}
            wf["olc"] = {"class_type": "ImageScale", "inputs": {"image": ["img", 0], "upscale_method": "lanczos", "width": width, "height": height, "crop": "center"}}
            wf["ilk"] = {"class_type": "MiniMaxH3AddGuide", "inputs": {"positive": kosul, "vae": ["vae", 0], "latent": ["i2v", 1],
                                                                       "image": ["olc", 0], "frame_idx": 0}}
            kosul = ["ilk", 0]
    else:
        if frame_name:
            wf["img"] = {"class_type": "LoadImage", "inputs": {"image": frame_name}}
            wf["olc"] = {"class_type": "ImageScale", "inputs": {"image": ["img", 0], "upscale_method": "lanczos", "width": width, "height": height, "crop": "center"}}
            i2v["first_frame"] = ["olc", 0]
        if last_frame_name and not continuation:
            wf["son"] = {"class_type": "LoadImage", "inputs": {"image": last_frame_name}}
            i2v["last_frame"] = ["son", 0]
        wf["i2v"] = {"class_type": "MiniMaxH3ImageToVideo", "inputs": i2v}
        kosul = ["i2v", 0]
    if last_frame_name and (continuation or wf["i2v"]["class_type"] == "MiniMaxH3ReferenceToVideo"):
        wf["son"] = {"class_type": "LoadImage", "inputs": {"image": last_frame_name}}
        wf["son_kilavuz"] = {"class_type": "MiniMaxH3AddGuide", "inputs": {
            "positive": kosul, "vae": ["vae", 0], "latent": ["i2v", 1],
            "image": ["son", 0], "frame_idx": -1}}
        kosul = ["son_kilavuz", 0]
    for n, (ad, ek) in enumerate(additional_images):
        if ek["rol"] == "referans":
            continue
        input_data, kilavuz = f"ek{n}", f"kare{n}"
        wf[input_data] = {"class_type": "LoadImage", "inputs": {"image": ad}}
        frame = -1 if ek["rol"] == "son" else min(length - 1, max(1, round(ek["sn"] * FPS)))
        wf[kilavuz] = {"class_type": "MiniMaxH3AddGuide", "inputs": {"positive": kosul, "vae": ["vae", 0],
                                                                    "latent": ["i2v", 1], "image": [input_data, 0], "frame_idx": frame}}
        kosul = [kilavuz, 0]
    if continuation:
        wf["dv"] = {"class_type": "VHS_LoadVideoPath", "inputs": {
            "video": str(continuation), "force_rate": FPS, "custom_width": width, "custom_height": height,
            "frame_load_cap": DEVAM_KARE, "skip_first_frames": 0, "select_every_nth": 1}}
        wf["kil"] = {"class_type": "MiniMaxH3AddGuide", "inputs": {"positive": kosul, "vae": ["vae", 0], "latent": ["i2v", 1],
                                                                   "image": ["dv", 0], "frame_idx": 0}}
        kosul = ["kil", 0]
    if audio_reference and audio_method == "kilavuz":  # kilavuz: referans ses normal i2v'de 0. kareden itibaren sabitlenir (deney, 2026-12-10)
        wf["svae"] = {"class_type": "VAELoader", "inputs": {"vae_name": SES_VAE}}
        wf["sref"] = {"class_type": "LoadAudio", "inputs": {"audio": audio_reference}}
        wf["sesk"] = {"class_type": "MiniMaxH3AddGuide", "inputs": {"positive": kosul, "audio_vae": ["svae", 0], "latent": ["i2v", 1],
                                                                    "audio": ["sref", 0], "frame_idx": 0}}
        kosul = ["sesk", 0]
    wf["kay"] = {"class_type": "H3KosulKaydet", "inputs": {"positive": kosul, "latent": ["i2v", 1], "ad": conditioning_name}}
    return wf


def _stage_two(conditioning_name, latent_name, seed, settings=None):
    """ayar (is klasorundeki h3_ayar.json, deney icin): {"adim": 12, "shift": [6, 4], "lora": [["ad.safetensors", 0.7]]}"""
    settings = settings or {}
    sh = settings.get("shift", SHIFT)
    wf = {
        "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": select_unet(settings), "weight_dtype": "default"}},
        "shift": {"class_type": "MiniMaxH3SigmaShift", "inputs": {"model": ["unet", 0], "shift_video": sh[0], "shift_audio": sh[1]}},
        "kos": {"class_type": "H3KosulYukle", "inputs": {"ad": conditioning_name}},
        "noise": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "guider": {"class_type": "BasicGuider", "inputs": {"model": ["shift", 0], "conditioning": ["kos", 0]}},
        "samp": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": SAMPLER}},
        "sig": {"class_type": "BasicScheduler", "inputs": {"model": ["shift", 0], "scheduler": "simple", "steps": settings.get("adim", ADIM), "denoise": 1}},
        "run": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["noise", 0], "guider": ["guider", 0], "sampler": ["samp", 0],
                                                                 "sigmas": ["sig", 0], "latent_image": ["kos", 1]}},
        "lkay": {"class_type": "H3KosulKaydet", "inputs": {"positive": ["kos", 0], "latent": ["run", 0], "ad": latent_name}},
    }
    previous = ["unet", 0]
    if settings.get("memory_optimization") is True:
        wf["memory"] = {"class_type": "H3MemoryOptimization", "inputs": {
            "model": previous, "fused_qkv": "auto", "mlp_memory": "auto",
            "chunk_rows": 4096, "preserve_precision": True, "precision_mode": "Auto",
            "qkv_streaming_mode": "Auto", "embedding_memory_mode": "Auto",
            "kitchen_v_memory_mode": "Standard",
        }}
        previous = ["memory", 0]
    if settings.get("sparse_attention") is True:
        wf["sparse"] = {"class_type": "H3SparseAttention", "inputs": {
            "model": previous, "video_budget": 0.15, "denser_early_late_steps": True,
        }}
        previous = ["sparse", 0]
    for j, (name, strength) in enumerate(settings.get("lora", [])):
        wf[f"lora{j}"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": previous, "lora_name": name, "strength_model": strength}}
        previous = [f"lora{j}", 0]
    wf["shift"]["inputs"]["model"] = previous
    return wf


def _stage_three(latent_name, prefix, tile_size):
    lat = ["kos", 1]
    wf = {"kos": {"class_type": "H3KosulYukle", "inputs": {"ad": latent_name}},
          "vae": {"class_type": "VAELoader", "inputs": {"vae_name": VAE}},
          "dec": ({"class_type": "VAEDecodeTiled", "inputs": {"samples": lat, "vae": ["vae", 0], "tile_size": 512, "overlap": 64,
                                                              "temporal_size": 64, "temporal_overlap": 8}}
                  if tile_size else {"class_type": "VAEDecode", "inputs": {"samples": lat, "vae": ["vae", 0]}}),
          pipeline_engine.SAVE_NODE_ID: {"class_type": "SaveImage", "inputs": {"images": ["dec", 0], "filename_prefix": f"{prefix}/f"}},
          "svae": {"class_type": "VAELoader", "inputs": {"vae_name": SES_VAE}},
          "sdec": {"class_type": "VAEDecodeAudio", "inputs": {"samples": lat, "vae": ["svae", 0]}},
          pipeline_engine.SES_NODE_ID: {"class_type": "SaveAudio", "inputs": {"audio": ["sdec", 0], "filename_prefix": f"{prefix}/ses"}}}
    return wf


FREE_MIN_GB = 99  # /free sonrasi bos RAM bundan azsa restart (0.4 MP olcum: /free sonrasi ~18 GB bos)


def release_models(restart, log):
    """Restart yerine ComfyUI /free: modeller ve onbellek bosalir (~3 sn, restart ~30 sn). Basarisizsa ya da RAM yetmezse restart."""
    try:
        request_data = urllib.request.Request(pipeline_engine.SUNUCU + "/free", data=json.dumps({"unload_models": True, "free_memory": True}).encode(),
                                       headers={"Content-Type": "application/json"})
        urllib.request.urlopen(request_data, timeout=30).close()
        time.sleep(3)
        empty = psutil.virtual_memory().available / 2**30
    except OSError as e:
        log(f"   /free basarisiz ({e}), yeniden baslatiliyor")
        return restart()
    if empty < FREE_MIN_GB:
        log(f"   /free sonrasi bos RAM {empty:.1f} GB < {FREE_MIN_GB}, yeniden baslatiliyor")
        return restart()
    log(f"   /free: bos RAM {empty:.1f} GB (restart yok)")


def continuation_video(frames, target):
    """Onceki parcanin son DEVAM_KARE karesinden kisa mp4 (VHS_LoadVideoPath okur)."""
    with tempfile.TemporaryDirectory() as td:
        for j, k in enumerate(frames[-DEVAM_KARE:]):
            (Path(td) / f"{j:04d}.png").write_bytes(k.read_bytes())
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(Path(td) / "%04d.png"),
                        "-c:v", "libx264", "-crf", "10", "-pix_fmt", "yuv420p", str(target)], check=True)
    return target


# H3 sesi prompttan uretir; tarif yoksa ses rastgele (muzik, konusma) olabiliyor. Promptta "Audio:" yoksa bu eklenir.
VARSAYILAN_SES = "Audio: natural room sound, breathing and moans only, no dialogue, no music."


def add_audio(prompt):
    # 2D v2 promptlari MiniMax rehberi bicimindedir; sesi overall_soundscape alaninda tarif eder (2026-12-10)
    if "audio:" in prompt.lower() or "overall_soundscape:" in prompt:
        return prompt
    return f"{prompt.rstrip()} {VARSAYILAN_SES}"


def record_spec(record):
    """Specs sekmesi icin olcum ekler; yazilamazsa uretimi bozmaz."""
    try:
        with SPECS.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass


def is_partial(r):
    """Coken parca diskteki kosul/latent'ten devam ettiyse asama 1 (ve 2) olculmedi; toplam_sn gercek sureden kisa."""
    a = r.get("asama") or {}
    return bool(r.get("kismi")) or (r.get("kaynak") == "zincir" and r.get("sonuc") == "tamam" and not ("1" in a and "2" in a))


def specler():
    """Olcumler; kismi (diskten devam) kayitlar "kismi": true ile isaretli (eski kayitlar asama alanindan anlasilir)."""
    if not SPECS.exists():
        return []
    rs = [json.loads(s) for s in SPECS.read_text(encoding="utf-8").splitlines() if s.strip()]
    for r in rs:
        if is_partial(r):
            r["kismi"] = True
    return rs


def generate_segment(work, i, prompt, mp, seconds, seed, prefix, restart, starting_frame=None, previous_frames=None, log=print, *, last_frame=None):
    """parca_uret_ic'i calistirir ve sonucu (sureler, cozunurluk, coktu mu) Specs kaydina ekler."""
    olcum = {"zaman": time.strftime("%Y-%m-%d %H:%M"), "kaynak": "zincir", "is": work, "parca": i, "mp": mp, "sn": seconds,
             "devam": bool(previous_frames), "asama": {}}
    start = time.time()
    try:
        output = _generate_segment(work, i, prompt, mp, seconds, seed, prefix, restart, starting_frame, previous_frames, log, olcum, last_frame=last_frame)
        olcum["sonuc"] = "tamam"
        return output
    except BaseException as e:
        olcum["sonuc"] = "cokme" if "ÇÖKME" in str(e) else "hata"
        olcum["not"] = str(e)[:200]
        raise
    finally:
        olcum["toplam_sn"] = int(time.time() - start)
        record_spec(olcum)


def _generate_segment(workspace, i, prompt, mp, seconds, seed, prefix, restart, starting_frame, previous_frames, log, measurements, *, last_frame=None):
    """Bir parcayi uretir; Wan workflow'u gibi calistir_bekle ciktisi doner (SAVE_NODE_ID kareler, SES_NODE_ID ses).
    baslangic_png: ilk parca karesi (bayt). onceki_kareler: onceki parcanin PNG yollari (2. parcadan itibaren, son 22'si kilavuz).
    yeniden(): ComfyUI'i yeniden baslatir (zincir_comfy.comfy_yeniden + bekci); asama 1 oncesi ve gerekirse /free yerine."""
    prompt = add_audio(prompt)
    source = Image.open(BytesIO(starting_frame or last_frame)) if not previous_frames else Image.open(previous_frames[-1])
    g, y = frame_dimensions(*source.size, mp)
    if previous_frames:  # devamda boyut onceki parcayla birebir ayni olmali
        g, y = source.size
    uzunluk = frame_count(seconds)
    measurements.update(genislik=g, yukseklik=y, kare=uzunluk)
    ayar_yol = pipeline_engine.KOK / "zincir_isler" / workspace / "h3_ayar.json"
    setting = json.loads(ayar_yol.read_text(encoding="utf-8")) if ayar_yol.exists() else {}
    if eksik := missing_files(settings=setting):
        raise SystemExit(f"H3 model dosyalari eksik: {eksik}")
    measurements["h3_unet"] = select_unet(setting)
    if setting:
        measurements["ayar"] = setting
    # is klasorunde ses_ref.wav varsa ses referansi olarak verilir; ComfyUI input'una kopyalanir.
    # h3_ayar.json "ses_yontemi": "ref2va" (varsayilan, yalniz 1. parca) | "kilavuz" (2026-12-10 deney: normal i2v,
    # ses MiniMaxH3AddGuide ile 0. kareye sabitlenir; "ses_her_parca": true ise devam parcalarina da)
    ses_yontemi = setting.get("ses_yontemi", "ref2va")
    ref_kaynak = pipeline_engine.KOK / "zincir_isler" / workspace / "ses_ref.wav"
    ses_ref = None
    if ref_kaynak.exists() and (not previous_frames or (ses_yontemi == "kilavuz" and setting.get("ses_her_parca"))):
        ses_ref = f"zincir_{workspace}_ses_ref.wav"
        (pipeline_engine.KOK / "input" / ses_ref).write_bytes(ref_kaynak.read_bytes())
        measurements["ses_ref"] = ses_yontemi
    is_klasoru = ayar_yol.parent
    ekler = []
    if starting_frame and not previous_frames:
        is_ayari = json.loads((is_klasoru / "is.json").read_text(encoding="utf-8")) if (is_klasoru / "is.json").exists() else {}
        ekler = [(ek, (is_klasoru / f"h3_gorsel_{n}.png").read_bytes())
                 for n, ek in enumerate(is_ayari.get("h3_gorseller", [])) if ek["rol"] != "son"]
    # imza: parca yeniden cekilir ya da tarif degisirse eski kosul/latent kullanilmasin (coken parcada ayni girdi = devam)
    imza = hashlib.sha1(json.dumps([prompt, g, y, uzunluk, seed, bool(previous_frames), ses_ref and ses_yontemi, setting,
                                    hashlib.sha1(starting_frame).hexdigest() if starting_frame else "",
                                    *[(ek, hashlib.sha1(veri).hexdigest()) for ek, veri in ekler],
                                    *([["son", hashlib.sha1(last_frame).hexdigest()]] if last_frame else [])]).encode()).hexdigest()[:8]
    conditioning_name = f"zincir_{workspace}_p{i:02d}_{imza}"
    latent_ad = f"{conditioning_name}_lat"
    if not (KOSUL / f"{latent_ad}.pt").exists():
        if not (KOSUL / f"{conditioning_name}.pt").exists():
            restart()
            start = time.time()
            log(f"   H3 asama 1/3: metin kodlayici + {'onceki parcanin son ' + str(DEVAM_KARE) + ' karesi' if previous_frames else 'ilk kare'} ({g}x{y}, {uzunluk} kare)")
            kare_adi = pipeline_engine.upload_image_file(starting_frame, f"{workspace}_p{i:02d}_h3.png") if starting_frame and not previous_frames else None
            dv = continuation_video(previous_frames, pipeline_engine.KOK / "input" / f"zincir_{workspace}_p{i:02d}_devam.mp4") if previous_frames else None
            ek_gorseller = [(pipeline_engine.upload_image_file(veri, f"{workspace}_h3_ek{n}.png"), ek)
                           for n, (ek, veri) in enumerate(ekler)]
            son_adi = pipeline_engine.upload_image_file(last_frame, f"{workspace}_p{i:02d}_h3_son.png") if last_frame else None
            pipeline_engine.submit_and_wait(
                _stage_one(prompt, g, y, uzunluk, conditioning_name, kare_adi, dv, ses_ref, ses_yontemi, ek_gorseller, son_adi),
                stage="h3_kosul",
            )
            measurements["asama"]["1"] = int(time.time() - start)
            log(f"   asama 1: {measurements['asama']['1']} sn")
            release_models(restart, log)
        else:
            measurements["kismi"] = True  # asama 1 onceki (coken) denemede yapildi; sure eksik
            restart()  # kosul diskten: onceki ComfyUI'in durumu bilinmiyor
        start = time.time()
        log(f"   H3 asama 2/3: ornekleme ({select_unet(setting)}, euler {setting.get('adim', ADIM)}, shift {setting.get('shift', SHIFT)}, lora {setting.get('lora', [])})")
        pipeline_engine.submit_and_wait(_stage_two(conditioning_name, latent_ad, seed, setting), stage="h3_sampling")
        measurements["asama"]["2"] = int(time.time() - start)
        log(f"   asama 2: {measurements['asama']['2']} sn")  # 2->3 restart yok: cozme ayni ComfyUI'da (A/B -40 sn)
    else:
        log("   H3: kayitli latent var, sadece cozme")
        measurements["kismi"] = True
        restart()
    start = time.time()
    log("   H3 asama 3/3: video + ses cozme")
    output = pipeline_engine.submit_and_wait(_stage_three(latent_ad, prefix, g * y > 500_000), stage="h3_decode")
    measurements["asama"]["3"] = int(time.time() - start)
    log(f"   asama 3: {measurements['asama']['3']} sn")
    return output


def clear_temporary_files(work):
    """Is bitince kosul/latent ve devam videolari silinir."""
    for p in list(KOSUL.glob(f"zincir_{work}_p*.pt")) + list((pipeline_engine.KOK / "input").glob(f"zincir_{work}_p*_devam.mp4")):
        p.unlink(missing_ok=True)

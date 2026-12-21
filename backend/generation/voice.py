"""Videonun sesini Seed-VC ile hedef bir sese cevirir (ses kimligi tum video boyunca ayni kalsin diye; H3'un referans sesi
ilk cumleden sonra kendi sesine donuyor, 2026-12-10). Is klasorunde ses_hedef.wav varsa zincir video bitince calisir.
Seed-VC ayri klasorde, ComfyUI'in venv'iyle ayri surec olarak calisir. Windows ROCm icin
inference.py'de MIOpen/SDPA kapatildi; ComfyUI Baslat.bat gibi PYTORCH_CUDA_ALLOC_CONF bosaltilir (yoksa RAM patliyor)."""
from core.compatibility import legacy_parameters
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

from generation import engine as pipeline_engine

SEEDVC = Path(os.environ.get("STUDIO_SEEDVC_ROOT") or Path.home() / "seed-vc").expanduser().resolve()
HEDEF_AD = "ses_hedef.wav"
ADIM = 25


@legacy_parameters(klasor="folder")
def target_audio(folder):
    p = Path(folder) / HEDEF_AD
    return p if p.exists() else None


def _release_gpu(log):
    """ComfyUI'daki modeller VRAM'den atilir; Seed-VC ile ayni anda GPU kullanilmasin."""
    try:
        request_data = urllib.request.Request(pipeline_engine.SUNUCU + "/free", data=json.dumps({"unload_models": True, "free_memory": True}).encode(),
                                       headers={"Content-Type": "application/json"})
        urllib.request.urlopen(request_data, timeout=30).close()
    except OSError as e:
        log(f"   Seed-VC: ComfyUI /free olmadi ({e}), devam")


@legacy_parameters(hedef="target")
def translate(video, target, log):
    """video'nun sesini hedef sese cevirir, video yerinde guncellenir; asil ses <ad>_asil_ses.flac olarak saklanir.
    Hata olursa video degismez (False doner)."""
    video = Path(video)
    if not (SEEDVC / "korumali.py").exists():
        log("   Seed-VC kurulu degil, ses cevirme atlandi")
        return False
    _release_gpu(log)
    log(f"Seed-VC: ses {target.name} sesine cevriliyor...")
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        source = td / "kaynak.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", "44100", str(source)], check=True)
        output = td / "cikti"
        env = {**os.environ, "PYTORCH_CUDA_ALLOC_CONF": "", "PYTORCH_ALLOC_CONF": "", "PYTHONIOENCODING": "utf-8",
               "PYTHONPATH": str(SEEDVC / "deps")}
        sonuc = subprocess.run([sys.executable, str(SEEDVC / "korumali.py"), "--source", str(source), "--target", str(target),
                                "--output", str(output), "--diffusion-steps", str(ADIM), "--fp16", "False"],
                               cwd=SEEDVC, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        wavlar = list(output.glob("*.wav")) if output.exists() else []
        if sonuc.returncode or not wavlar:
            last = [s for s in (sonuc.stdout + sonuc.stderr).splitlines() if s.strip() and not s.startswith("0x0000")][-3:]
            log(f"   Seed-VC HATA (kod {sonuc.returncode}), asil ses kaldi: {' | '.join(last)[:300]}")
            return False
        asil = video.with_name(f"{video.stem}_asil_ses.flac")
        if not asil.exists():
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-vn", "-c:a", "flac", str(asil)], check=True)
        gecici = td / video.name
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-i", str(wavlar[0]), "-map", "0:v", "-map", "1:a",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(gecici)], check=True)
        shutil.move(gecici, video)
    log("   Seed-VC: ses cevrildi (asil ses: " + asil.name + ")")
    return True

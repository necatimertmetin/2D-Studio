"""Video onizlemesi ve kare secimi icin FFmpeg yardimcilari."""
from core.compatibility import legacy_parameters
import json
import subprocess
from pathlib import Path

from studio_paths import comfy_root

KOK = comfy_root(Path(__file__).resolve().parents[2])
FPS = 16


@legacy_parameters(cikti="output", bas="start", sure="duration")
def normalize_video(input_file, output, start=0.0, duration=10.0, kisa_kenar=720, fps=FPS):
    """Video ya da GIF icin MP4 onizlemesi hazirlar. Ses atilir. fps=None: kaynagin kare hizi korunur (kare secici onizlemesi).
    Saniyede bir anahtar kare + faststart: telefon tarayicisi kaydirirken hizli atlar, dosya inmeden oynatmaya baslar."""
    vf = (f"fps={fps}," if fps else "") + f"scale='if(lt(iw,ih),min({kisa_kenar},iw),-2)':'if(lt(iw,ih),-2,min({kisa_kenar},ih))',format=yuv420p"
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{max(0.0, start):.3f}", "-t", f"{duration:.3f}", "-i", str(input_file),
                        "-an", "-vf", vf, "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-g", str(fps or 30),
                        "-movflags", "+faststart", str(output)],
                       capture_output=True, text=True)
    if r.returncode != 0 or not Path(output).exists():
        raise RuntimeError(f"Video okunamadı: {(r.stderr or '').strip()[:300]}")
    return Path(output)


def video_info(video):
    """(sure sn, fps): ffprobe; kare secicinin kaydirici adimi ve siniri."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=avg_frame_rate:format=duration",
                        "-of", "json", str(video)], capture_output=True, text=True)
    try:
        j = json.loads(r.stdout)
        duration = float(j["format"]["duration"])
        pay, payda = (j["streams"][0].get("avg_frame_rate") or "0/1").split("/")
        fps = float(pay) / float(payda) if float(payda) else 0.0
    except (ValueError, KeyError, IndexError, ZeroDivisionError):
        raise RuntimeError("Videonun süresi okunamadı.")
    return round(duration, 3), round(fps if 1 <= fps <= 240 else 30.0, 3)


def frame_jpeg(video, t, en_uzun=2048, kalite=3):
    """t anindaki kare JPEG (ffmpeg, dondurme bilgisi uygulanir). Mobil tarayici videoyu cizmese de sayfa bunu gosterir / ekler."""
    vf = f"scale='if(gt(iw,ih),min({en_uzun},iw),-2)':'if(gt(iw,ih),-2,min({en_uzun},ih))'"
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", str(video), "-frames:v", "1", "-vf", vf,
                        "-q:v", str(kalite), "-f", "image2pipe", "-vcodec", "mjpeg", "-"], capture_output=True)
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError("Kare alınamadı.")
    return r.stdout

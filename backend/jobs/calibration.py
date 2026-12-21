"""Local, hardware-aware production timing samples and conservative estimates."""
import json
import math
import os
import platform
import subprocess
import threading
import time
from functools import lru_cache
from pathlib import Path
from statistics import median

from core.krea_timing import count_characters, estimate_tokens

_lock = threading.Lock()
MAX_SAMPLES = 2000


def hardware_key():
    import psutil
    from host_hardware import hardware_snapshot

    gpu = hardware_snapshot().get("gpu_name") or "unknown"
    return f"{platform.system()}|{platform.machine()}|{gpu}|{round(psutil.virtual_memory().total / 2**30)}GiB"


def journal_path():
    from core.state import SIRA_DOSYA
    return SIRA_DOSYA.parent / "production_timings.jsonl"


def tokens(text):
    return estimate_tokens(*count_characters(text)) if isinstance(text, str) else 0


@lru_cache(maxsize=256)
def _video_seconds(path, stamp):
    result = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", path],
                            capture_output=True, text=True, timeout=10, check=True)
    return float(json.loads(result.stdout)["format"]["duration"])


def features(row):
    """Describe the actual requested work, using the same units at train and query time."""
    from generation import engine

    job = row.get("yap") or {}
    if not isinstance(job, dict):
        return None
    ad = job.get("ad")
    try:
        if ad == "duzenle":
            model = job.get("model")
            if not model:
                return None
            mode = "regional" if job.get("bolgesel") else "edit" if job.get("png") else "text"
            size = job.get("mp")
            if not size and mode == "edit":
                from core.state import SIRA_GIRDI
                if isinstance(job.get("png"), str):
                    with __import__("PIL.Image", fromlist=["open"]).open(SIRA_GIRDI / job["png"]) as im:
                        size = im.width * im.height / 1e6
            if not size:
                aspect = job.get("boyut") or "3:4"
                w, h = (engine.krea_image_dimensions(aspect) if model == "krea" else engine.image_dimensions(aspect))
                size = w * h / 1e6
            default_steps = engine.DUZENLE_MODELLER.get(model, {}).get("ornek", {}).get("steps", 10)
            steps = float(job.get("adim") or default_steps)
            return {"kind": "image", "model": model, "mode": mode, "mp": float(size),
                    "steps": steps, "tokens": tokens(job.get("prompt")) if job.get("prompt") else int(job.get("tokens") or 0)}
        if ad in ("zincir", "zincir_rife", "zincir_ses"):
            settings = row.get("ayar") or {}
            if not settings.get("parcalar"):
                from core.state import ISLER, IS_ADI
                name = job.get("klasor", "")
                if not IS_ADI.fullmatch(name):
                    return None
                settings = json.loads((ISLER / name / "is.json").read_text(encoding="utf-8"))
            model = settings.get("model") or "wan"
            if ad == "zincir_ses":
                return {"kind": "audio", "model": job.get("model") or "mmaudio", "mode": "video_sound",
                        "seconds": sum(map(float, settings.get("sureler") or [])), "steps": job.get("adim") or 25,
                        "tokens": sum(tokens(p) for p in job.get("sesler") or [])}
            if model == "h3":
                return None
            durations = settings.get("sureler") or []
            prompts = settings.get("parcalar") or []
            seconds = sum(map(float, durations))
            if not seconds or not prompts:
                return None
            return {"kind": "video", "model": model, "mode": "rife" if ad == "zincir_rife" else "keyframe" if settings.get("anahtar") else "normal",
                    "mp": float(settings.get("mp") or 0.38), "seconds": seconds, "parts": len(prompts),
                    "tokens": sum(tokens(p.get("en")) for p in prompts)}
        if ad == "muzik":
            return {"kind": "audio", "model": job.get("model") or "ace_xl", "mode": "music",
                    "seconds": float(job["seconds"]), "steps": 8, "tokens": tokens(job.get("description")) + tokens(job.get("lyrics"))}
        if ad == "ses":
            path = Path(job["video"])
            seconds = _video_seconds(str(path), path.stat().st_mtime_ns)
            return {"kind": "audio", "model": job.get("model") or "mmaudio", "mode": "video_sound",
                    "seconds": seconds, "steps": job.get("adim") or 25, "tokens": tokens(job.get("tarif"))}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
        return None
    return None


def _work(f):
    if f["kind"] == "image":
        return f["mp"] * f["steps"] * (1 + 0.08 * math.log1p(f.get("tokens", 0) / 128))
    if f["kind"] == "video":
        return f["mp"] * f["seconds"] + 0.5 * f["parts"]
    return f["seconds"] * (f.get("steps") or 8) / 8


def predict(query, samples):
    """Weighted local ratios. Return None when no comparable samples exist."""
    if not query:
        return None
    matches = []
    for sample in samples:
        f = sample.get("features") or {}
        if any(f.get(k) != query.get(k) for k in ("kind", "model", "mode")):
            continue
        try:
            # Krea has a sharp VRAM threshold. Avoid extrapolating across it.
            if query["kind"] == "image" and query["model"] == "krea":
                if not 0.8 <= float(f["mp"]) / float(query["mp"]) <= 1.25:
                    continue
            duration = float(sample["seconds"])
            work = _work(f)
            target = _work(query)
            if not all(math.isfinite(v) and v > 0 for v in (duration, work, target)):
                continue
            keys = {"image": ("mp", "steps"), "video": ("mp", "seconds", "parts"), "audio": ("seconds", "steps")}[query["kind"]]
            distance = sum(abs(math.log(float(f[k]) / float(query[k]))) for k in keys)
            distance += abs(math.log1p(f.get("tokens", 0) / 128) - math.log1p(query.get("tokens", 0) / 128)) * 0.2
            ratio = min(4, max(0.25, target / work))
            overhead = {"image": 10, "video": 20, "audio": 10}[query["kind"]]
            fixed = min(overhead, duration * 0.5)
            estimate = fixed + (duration - fixed) * ratio
            matches.append((distance, estimate))
        except (KeyError, ValueError, TypeError, ZeroDivisionError):
            continue
    if not matches:
        return None
    nearest = sorted(matches)[:12]
    weighted = sorted((estimate, 1 / (0.15 + distance) ** 2) for distance, estimate in nearest)
    half = sum(weight for _, weight in weighted) / 2
    cumulative = 0
    for estimate, weight in weighted:
        cumulative += weight
        if cumulative >= half:
            return max(1, round(estimate))
    return None


@lru_cache(maxsize=4)
def _read(path, stamp):
    rows = []
    try:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                if isinstance(row, dict):
                    rows.append(row)
            except ValueError:
                continue
    except OSError:
        pass
    return rows[-MAX_SAMPLES:]


def samples():
    path = journal_path()
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        return []
    hardware = hardware_key()
    return [r for r in _read(str(path), stamp) if r.get("hardware") == hardware]


def estimate(row):
    query = features(row)
    return predict(query, samples()) if query else None


def record(row, seconds, predicted=None):
    job = row.get("yap") or {}
    if not isinstance(job, dict):
        return  # GPU sessions and other callbacks are not production samples.
    if job.get("ad") == "zincir":
        from core.state import ISLER, IS_ADI
        name = job.get("klasor", "")
        expected = len((row.get("ayar") or {}).get("parcalar") or [])
        if not IS_ADI.fullmatch(name) or not expected:
            return
        folder = ISLER / name
        if not all((folder / f"p{i:02d}" / "tamam").is_file() for i in range(1, expected + 1)):
            return  # Early finishes must not train a full-job estimate.
    f = features(row)
    if not f or not math.isfinite(seconds) or seconds < 1:
        return
    entry = {"at": time.time(), "hardware": hardware_key(), "features": f,
             "seconds": round(seconds, 2), "predicted": predicted}
    path = journal_path()
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(entry, ensure_ascii=False) + "\n")


def accuracy():
    """Report observed pre-run prediction error for completed local jobs."""
    errors = {}
    for row in samples():
        actual, predicted = row.get("seconds"), row.get("predicted")
        if isinstance(actual, (int, float)) and actual > 0 and isinstance(predicted, (int, float)) and predicted > 0:
            f = row.get("features") or {}
            errors.setdefault((f.get("kind"), f.get("model")), []).append(abs(predicted - actual) / actual * 100)
    return [{"kind": kind, "model": model, "count": len(values), "median_error_pct": round(median(values), 1)}
            for (kind, model), values in sorted(errors.items())]

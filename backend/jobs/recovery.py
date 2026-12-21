"""Conservative reconciliation of persisted queue rows and their output files."""
import json
import math
import re
import subprocess
from pathlib import Path

from PIL import Image

from generation.engine import model_fps, segment_is_ready
from core.state import IS_ADI


def _valid_media(path, kind):
    try:
        if not path.is_file() or path.stat().st_size == 0:
            return False
        if kind == "image":
            with Image.open(path) as image:
                image.verify()
            return True
        with path.open("rb") as stream:
            header = stream.read(16)
        signature = (len(header) >= 12 and header[4:8] == b"ftyp") if kind == "video" else (
            header.startswith(b"ID3") or (len(header) >= 2 and header[0] == 0xff and header[1] & 0xe0 == 0xe0))
        if not signature:
            return False
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type:format=duration",
                                "-of", "json", str(path)], capture_output=True, text=True, timeout=15)
        if probe.returncode:
            return False
        info = json.loads(probe.stdout)
        return float(info.get("format", {}).get("duration", 0)) > 0 and any(
            stream.get("codec_type") == kind for stream in info.get("streams", []))
    except (OSError, ValueError, SyntaxError, subprocess.TimeoutExpired):
        return False


def completed_output(row, output_root, jobs_root):
    """Return (relative output, kind) only for an unambiguous valid result."""
    job = row.get("yap") or {}
    if not isinstance(job, dict):
        return None
    try:
        if job.get("ad") == "duzenle":
            identity = job.get("recovery_id", "")
            if not re.fullmatch(r"[0-9a-f]{32}", identity):
                return None
            folder = Path(output_root) / "duzenle"
            candidates = [p for p in folder.glob(f"studio_{identity}_*.png")
                          if p.resolve().is_relative_to(Path(output_root).resolve())]
            if len(candidates) == 1 and _valid_media(candidates[0], "image"):
                return candidates[0].relative_to(output_root).as_posix(), "image"
        elif job.get("ad") == "muzik":
            name = job.get("name", "")
            if not re.fullmatch(r"[0-9a-f]{32}", name):
                return None
            folder = Path(output_root) / "audio" / "studio_music"
            candidates = [p for p in folder.glob(f"{name}_*.mp3")
                          if re.fullmatch(rf"{name}_[0-9]+_?\.mp3", p.name)
                          and p.resolve().is_relative_to(Path(output_root).resolve())]
            if len(candidates) == 1 and _valid_media(candidates[0], "audio"):
                return candidates[0].relative_to(output_root).as_posix(), "audio"
        elif job.get("ad") == "zincir":
            name = job.get("klasor", "")
            if not IS_ADI.fullmatch(name):
                return None
            folder = Path(jobs_root) / name
            if not folder.resolve().is_relative_to(Path(jobs_root).resolve()):
                return None
            settings = row.get("ayar") or json.loads((folder / "is.json").read_text(encoding="utf-8"))
            count = len(settings.get("parcalar") or [])
            fps = model_fps(settings.get("model", "wan"))
            final = folder / f"{name}_{fps * math.ceil(60 / fps)}fps.mp4"
            if count and _valid_media(folder / f"{name}.mp4", "video") and _valid_media(final, "video") and all(
                segment_is_ready(folder / f"p{i:02d}") for i in range(1, count + 1)
            ):
                return name, "video"
    except (OSError, ValueError, TypeError, RuntimeError):
        return None
    return None

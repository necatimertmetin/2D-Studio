import math

from generation import engine as pipeline_engine

PATH = pipeline_engine.KOK / "user" / "zincir_production_presets.json"
DEFAULTS = {"image_mp": 6.0, "video_mp": 0.6, "image_ratio": "16:9", "video_ratio": "16:9"}


def read():
    return {**DEFAULTS, **pipeline_engine.read_json(PATH)}


def save(values):
    result = {}
    for kind, low, high in (("image", 0.25, 16), ("video", 0.4, 4)):
        mp = float(values[f"{kind}_mp"])
        ratio = values[f"{kind}_ratio"]
        if not math.isfinite(mp) or mp <= 0 or (kind == "image" and not low <= mp <= high) or ratio not in pipeline_engine.BOYUTLAR:
            raise ValueError("Geçersiz üretim preset'i.")
        result.update({f"{kind}_mp": mp, f"{kind}_ratio": ratio})
    if result != read():
        pipeline_engine.write_json(PATH, result)
    return result


def guidance():
    p = read()
    mp = p["image_mp"]
    ceiling = 2000 if mp <= 2 else 1800 if mp <= 4 else 1600 if mp <= 6 else 1200
    video_ceiling = 1800 if p["video_mp"] <= 0.6 else 1400 if p["video_mp"] <= 1 else 1000
    return (f"Production sidebar presets are authoritative. Image: {mp:g} MP, {p['image_ratio']}; "
            f"target 600–{ceiling} English characters per prompt including spaces. "
            f"Video: {p['video_mp']:g} MP, {p['video_ratio']}; target 400–{video_ceiling} English characters "
            "per clip including sound fields. These are provisional guidance ranges. Honor explicit shorter requests. "
            "Use distinct visual or motion details and remove repeated phrases. Use the preset aspect ratio.")


def image_mp():
    return read()["image_mp"]


def video_mp():
    return read()["video_mp"]

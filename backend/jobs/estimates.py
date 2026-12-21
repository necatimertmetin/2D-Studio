"""Sira kartinda is basi tahmini sure; sayfa bunlari toplayip "Sirada bekleyen" basligina yazar (2026-12-02).

- Zincir video: ayni modelin (wan / acik ...) son bitmis islerinden "uretim sn / video sn" ortancasi x bu isin video suresi.
  Olcum: workflow_kaynak.json yazilisi (is basladi; is.json siraya eklenirken yazildigi icin bekleme sayilmasin diye o kullanilmaz)
  -> son mp4 (64fps varsa o). ComfyUI yeniden baslatmalari islerin icinde oldugu icin bu surelere zaten giriyor.
- Anahtar kare: gecmiste anahtar kareli olcum varsa o kullanilir, yoksa parca basina ANAHTAR_PARCA_SN eklenir.
  Onayli ise "onay": True; onay beklemesi tahmin edilemez, sayfa "+ onay" yazar.
- Ses / Krea duzenleme: mevcut ses_tahmini / duzenle_tahmini (son islerin ortancasi).
- Tahmini olmayan is: sn None; sayfa toplama "+" ekler.
Gecmis taramasi diski gezer; sonuc GECMIS_ONBELLEK_SN boyunca tutulur (sayfa 2 sn'de bir yokluyor).
"""
from core.compatibility import legacy_parameters
import json
import math
import time
from functools import lru_cache
from statistics import median

from PIL import Image

from generation.comfy import estimate_audio_duration
from core.state import CIKTI, ISLER, read_output_metadata, estimate_edit_time, estimate_krea_image_time
from core.krea_timing import count_characters, estimate_tokens
from . import calibration

ANAHTAR_PARCA_SN = 135        # k2e anahtar kare, parca basi ~1,5-3 dk (anahtar kare kutusundaki aciklama)
GECMIS_IS_SAYISI = 8          # model basina en son bu kadar bitmis is
GECMIS_ONBELLEK_SN = 60
TARAMA_SINIRI = 300           # en yeni bu kadar klasore bakilir

_onbellek = {"an": 0.0, "oranlar": {}}


@lru_cache(maxsize=1)
def _legacy_samples(bucket):
    """Local historical timings for cold start, before the timing journal exists."""
    rows = []
    try:
        images = sorted((CIKTI / "duzenle").glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)[:300]
    except OSError:
        images = []
    for path in images:
        try:
            d = read_output_metadata(path) or {}
            duration = float(d.get("sure_sn") or 0)
            if duration < 1 or not d.get("model"):
                continue
            with Image.open(path) as im:
                mp = im.width * im.height / 1e6
            model = d["model"]
            from generation import engine
            steps = d.get("adim") or engine.DUZENLE_MODELLER.get(model, {}).get("ornek", {}).get("steps", 10)
            mode = "regional" if d.get("bolgesel") else "edit" if d.get("girdi_var") else "text"
            rows.append({"seconds": duration, "features": {"kind": "image", "model": model, "mode": mode,
                         "mp": mp, "steps": steps, "tokens": calibration.tokens(d.get("en"))}})
        except (OSError, ValueError, TypeError):
            continue
    try:
        folders = sorted(ISLER.glob("[0-9]*"), reverse=True)[:TARAMA_SINIRI]
    except OSError:
        folders = []
    for folder in folders:
        try:
            measured = _job_duration(folder)
            if not measured or measured[3] == "h3":
                continue
            f = calibration.features({"yap": {"ad": "zincir", "klasor": folder.name}})
            if f:
                rows.append({"seconds": measured[0], "features": f})
        except (OSError, ValueError, TypeError):
            continue
    return rows


def calibrated(row):
    query = calibration.features(row)
    if not query:
        return None
    live = calibration.predict(query, calibration.samples())
    if live is not None:
        return live
    return calibration.predict(query, _legacy_samples(int(time.time() // GECMIS_ONBELLEK_SN)))


def estimate_image_time(job):
    if job.get("model") == "krea" and not job.get("png") and not job.get("bolgesel"):
        query = calibration.features({"yap": job})
        if (sn := calibration.predict(query, calibration.samples())) is not None:
            return sn
        return estimate_krea_image_time(job.get("boyut"), job.get("mp"), job.get("adim"),
                                calibration.tokens(job.get("prompt")) if job.get("prompt") else job.get("tokens"))
    if (sn := calibrated({"yap": job})) is not None:
        return sn
    return _has_edit_mode(job.get("model"))


def _job_duration(klasor):
    """(uretim sn, video sn, anahtar kareli mi) ya da None (bitmemis / eksik)."""
    source = klasor / "workflow_kaynak.json"
    bitis = next((p for p in (klasor / f"{klasor.name}_64fps.mp4", klasor / f"{klasor.name}.mp4") if p.exists()), None)
    if not source.exists() or not bitis:
        return None
    try:
        ayar = json.loads((klasor / "is.json").read_text(encoding="utf-8"))
        video_sn = sum(float(s) for s in ayar.get("sureler") or [])
    except (OSError, ValueError, TypeError):
        return None
    uretim = bitis.stat().st_mtime - source.stat().st_mtime
    if video_sn <= 0 or not 30 <= uretim <= 6 * 3600:  # yarim kalip gunler sonra biten is olcumu bozmasin
        return None
    return uretim, video_sn, bool(ayar.get("anahtar")), ayar.get("model") or "wan"


def video_ratios():
    """{(model, anahtar): video saniyesi basina uretim saniyesi (ortanca)}; onbellekli."""
    if time.time() - _onbellek["an"] < GECMIS_ONBELLEK_SN:
        return _onbellek["oranlar"]
    gruplar = {}
    try:
        klasorler = sorted((p for p in ISLER.iterdir() if p.is_dir() and p.name[:1].isdigit()), key=lambda p: p.name, reverse=True)
    except OSError:
        klasorler = []
    for k in klasorler[:TARAMA_SINIRI]:
        s = _job_duration(k)
        if not s:
            continue
        items = gruplar.setdefault((s[3], s[2]), [])
        if len(items) < GECMIS_IS_SAYISI:
            items.append(s[0] / s[1])
    oranlar = {g: sorted(v)[len(v) // 2] for g, v in gruplar.items()}
    _onbellek.update(an=time.time(), oranlar=oranlar)
    return oranlar


@lru_cache(maxsize=8192)
def _image_measurement(file, change):
    d = read_output_metadata(file)
    if not isinstance(d, dict) or not d.get("model") or not isinstance(d.get("sure_sn"), (int, float)):
        return None
    with Image.open(file) as image:
        w, h = image.size
    return {"model": d["model"], "tur": "gorsel", "is": file.name,
            "zaman": time.strftime("%Y-%m-%d %H:%M", time.localtime(change / 1e9)),
            "mp": round(w * h / 1e6, 3), "genislik": w, "yukseklik": h, "toplam_sn": d["sure_sn"]}


def generation_measurements():
    rows = []
    for file in (CIKTI / "duzenle").glob("*.png"):
        try:
            if row := _image_measurement(file, file.stat().st_mtime_ns):
                rows.append(row)
        except (OSError, ValueError):
            continue
    for folder in ISLER.glob("[0-9]*"):
        try:
            duration = _job_duration(folder)
            if duration and duration[3] != "h3":
                uretim, video, _, model = duration
                timestamp = (folder / "workflow_kaynak.json").stat().st_mtime
                rows.append({"model": model, "tur": "video", "is": folder.name,
                             "zaman": time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp)),
                             "sn": video, "toplam_sn": round(uretim)})
        except (OSError, ValueError):
            continue
    for kok in (CIKTI, ISLER):
        for file in kok.rglob("*.zincir.json"):
            try:
                d = json.loads(file.read_text(encoding="utf-8"))
                if d.get("tur") == "ses" and d.get("model") and isinstance(d.get("sure_sn"), (int, float)):
                    rows.append({"model": d["model"], "tur": "ses", "is": file.name.removesuffix(".zincir.json"),
                                 "zaman": time.strftime("%Y-%m-%d %H:%M", time.localtime(file.stat().st_mtime)),
                                 "toplam_sn": d["sure_sn"]})
            except (OSError, ValueError, AttributeError):
                continue
    return sorted(rows, key=lambda r: (r["zaman"], r["is"]), reverse=True)


@lru_cache(maxsize=1)
def _h3_measurements(change):
    from generation import h3 as h3_engine
    return h3_engine.specler()


@legacy_parameters(parcalar="parts")
def estimate_h3_time(mp, video_sn, parts=None):
    """H3'ün sabit koşullandırma süresini her parça için ayrı hesaplar."""
    from generation import h3 as h3_engine
    if not video_sn or video_sn <= 0:
        return None
    mp = float(mp or 0.68)
    if mp <= 0:
        return None
    olcumler = []
    try:
        degisiklik = h3_engine.SPECS.stat().st_mtime_ns
    except FileNotFoundError:
        return None
    for r in reversed(_h3_measurements(degisiklik)):
        if r.get("sonuc") != "tamam" or r.get("toplu") or r.get("kismi"):
            continue
        try:
            alan, duration, toplam = float(r["mp"]), float(r["sn"]), float(r["toplam_sn"])
            if min(alan, duration, toplam) <= 0 or not all(map(math.isfinite, (alan, duration, toplam))):
                continue
            asama = r.get("asama") or {}
            olcumler.append((alan, duration, toplam, asama))
        except (KeyError, TypeError, ValueError):
            continue
    if not olcumler:
        return None

    def segment_duration(sn):
        yakin = sorted(olcumler, key=lambda r: abs(math.log(r[0] / mp)) + abs(math.log(r[1] / sn)))[:8]
        asamali = [r for r in yakin if all(isinstance(r[3].get(k), (int, float)) and r[3][k] > 0 for k in ("1", "2", "3"))]
        if not asamali:
            return median(r[2] / r[1] * (mp / r[0]) * sn for r in yakin)
        kosul = median(r[3]["1"] for r in asamali)
        ornekleme = median(r[3]["2"] / r[1] * (mp / r[0]) * sn for r in asamali)
        cozme = median(r[3]["3"] / r[1] * (mp / r[0]) * sn for r in asamali)
        extra = median(max(0, r[2] - sum(r[3][k] for k in ("1", "2", "3"))) for r in asamali)
        return kosul + ornekleme + cozme + extra

    sureler = parts if parts else [video_sn]
    return round(sum(segment_duration(float(sn)) for sn in sureler if float(sn) > 0))


@legacy_parameters(klasor_adi="folder_name")
def estimate_video_time(folder_name, biten=()):
    """{"sn", "onay"}: sirada bekleyen zincir isinin tahmini."""
    try:
        ayar = json.loads((ISLER / folder_name / "is.json").read_text(encoding="utf-8"))
        video_sn = sum(float(s) for i, s in enumerate(ayar.get("sureler") or [], 1) if i not in biten)
    except (OSError, ValueError, TypeError):
        return {"sn": None, "onay": False}
    model, key = ayar.get("model") or "wan", ayar.get("anahtar") or None
    if model == "h3":
        if not video_sn:
            return {"sn": None, "onay": False}
        kalan = [float(s) for i, s in enumerate(ayar.get("sureler") or [], 1) if i not in biten]
        tahmin = estimate_h3_time(ayar.get("mp"), video_sn, kalan)
        if tahmin is not None:
            return {"sn": tahmin, "onay": False}
    elif video_sn:
        indices = [i for i in range(len(ayar.get("sureler") or [])) if i + 1 not in biten]
        prompts = ayar.get("parcalar") or []
        settings = dict(ayar, sureler=[ayar["sureler"][i] for i in indices],
                        parcalar=[prompts[i] if i < len(prompts) else {} for i in indices])
        sn = calibrated({"yap": {"ad": "zincir", "klasor": folder_name}, "ayar": settings})
        if sn is not None:
            return {"sn": sn, "onay": bool(key and key.get("onay", True))}
    oranlar = video_ratios()
    oran = oranlar.get((model, bool(key)))
    extra = 0
    if oran is None and key:  # anahtar kareli olcum yok: anahtarsiz oran + parca basi kare suresi
        oran, extra = oranlar.get((model, False)), ANAHTAR_PARCA_SN * len(ayar.get("parcalar") or [])
    return {"sn": round(oran * video_sn + extra) if oran else None, "onay": bool(key and key.get("onay", True))}


def estimate_queue_time(x):
    """Sira kaydi icin {"sn": int|None, "onay": bool}."""
    yap = x["yap"] if isinstance(x.get("yap"), dict) else {}
    name = yap.get("ad")
    if name == "zincir_rife":
        return {"sn": calibrated(x), "onay": False}
    if name == "zincir_ses":
        return {"sn": calibrated(x) or estimate_audio_duration(yap.get("model")), "onay": False}
    if name == "zincir":
        t = estimate_video_time(yap.get("klasor") or x.get("is_") or "")
        return t
    if name == "ses":
        return {"sn": calibrated(x) or estimate_audio_duration(yap.get("model")), "onay": False}
    if name == "muzik":
        return {"sn": calibrated(x), "onay": False}
    if name == "duzenle":
        return {"sn": estimate_image_time(yap), "onay": False}
    return {"sn": None, "onay": False}


_duzenle_onbellek = {}


def _has_edit_mode(model):
    """duzenle_tahmini cikti klasorunun tamamini gezer; sira yoklamasinda her 2 sn'de calismasin."""
    an, sn = _duzenle_onbellek.get(model, (0.0, None))
    if time.time() - an >= GECMIS_ONBELLEK_SN:
        sn = estimate_edit_time(model)
        _duzenle_onbellek[model] = (time.time(), sn)
    return sn

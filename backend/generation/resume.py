"""Zincirde bir parcadan itibaren yeniden cekim (2026-12-01).

Kesmesiz uzun zincirde bir parca kotu cikarsa (yuz kaydi, hareket tutmadi) o parca ve sonrakiler silinir,
is yeni seed'le (istege bagli yeni promptla) kaldigi yerden siraya girer. Onceki parcalar ve onlarin son kareleri aynen kalir.
Eski birlesik videolar silinmez, is klasorunde onceki/<zaman>/ altina tasinir.
"""
from core.compatibility import legacy_parameters
import json
import random
import shutil
from datetime import datetime

from aiohttp import web

from generation import engine as pipeline_engine
from core.state import IS_ADI, ISLER, durum, error_response, sira
from jobs.queue import job_queue_info, enqueue_job, queue_options


def _is_queued(ad):
    return any(isinstance(x["yap"], dict) and x["yap"].get("ad") == "zincir" and x["yap"].get("klasor") == ad for x in sira)


@legacy_parameters(klasor="folder", adet="count")
def delete_from_segment(folder, no, count):
    """no..adet parcalarinin karelerini ve kayitli latent'lerini siler (zincir_uret bitmis sayip atlamasin)."""
    latentler = pipeline_engine.OUTPUT / "latents" / "zincir" / folder.name
    for i in range(no, count + 1):
        shutil.rmtree(folder / f"p{i:02d}", ignore_errors=True)
        for alt in ("", "high"):
            for p in (latentler / alt).glob(f"p{i:02d}_*.latent"):
                p.unlink(missing_ok=True)
    videolar = sorted(folder.glob("*.mp4"))
    if videolar:
        target = folder / "onceki" / datetime.now().strftime("%Y%m%d-%H%M%S")
        target.mkdir(parents=True, exist_ok=True)
        for v in videolar:
            shutil.move(str(v), str(target / v.name))
    shutil.rmtree(folder / "kareler", ignore_errors=True)
    (folder / "son.latent").unlink(missing_ok=True)  # artik eski sonun latent'i; SVI devami yanlis kareden baslamasin


async def regenerate_from_segment(req):
    """{ad, no, en?, seed_ayni?}: no. parcadan itibaren yeniden ceker. en verilirse o parcanin promptu degisir."""
    g = await req.json()
    name = str(g.get("ad", ""))
    folder = ISLER / name
    if not IS_ADI.fullmatch(name) or not (folder / "is.json").exists():
        return error_response("İş bulunamadı.", 404)
    if (durum["calisiyor"] and durum["klasor"] == name) or _is_queued(name):
        return error_response("İş çalışıyor ya da sırada; önce durdur ya da bitmesini bekle.", 409)
    setting = json.loads((folder / "is.json").read_text(encoding="utf-8"))
    count = len(setting["parcalar"])
    try:
        no = int(g.get("no"))
    except (TypeError, ValueError):
        return error_response("Parça numarası geçersiz.")
    if not 1 <= no <= count:
        return error_response(f"Parça 1–{count} arası olmalı.")
    if no > 1 and not (folder / f"p{no - 1:02d}" / "tamam").exists():
        return error_response(f"{no - 1}. parça bitmemiş; yeniden çekim onun son karesinden başlar.", 409)
    en = str(g.get("en") or "").strip()[:2000]
    if en:
        setting["parcalar"][no - 1] = {"tr": "", "en": en}
    if not g.get("seed_ayni"):
        setting["seed"] = random.randint(0, 2**48)  # parca i seed + i kullanir; onceki parcalar bitmis, etkilenmez
    (folder / "bitir").unlink(missing_ok=True)
    (folder / "is.json").write_text(json.dumps(setting, ensure_ascii=False, indent=1), encoding="utf-8")
    delete_from_segment(folder, no, count)
    enqueue_job("zincir", f"{no}. parçadan yeniden · {name}", {"ad": "zincir", "klasor": name}, **queue_options(job_queue_info(folder)))
    return web.json_response({"ok": True})


def register_routes(app):
    app.add_routes([web.post("/api/parcadan_yeniden", regenerate_from_segment)])

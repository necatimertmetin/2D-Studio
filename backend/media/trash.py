"""Cop kutusu (kullanıcı, 2026-11-29): galeriden "Sil" artik kalici silmez, ciktiyi yan dosyalariyla output/_cop/<id>/ altina tasir.
Her kutuda kayit.json: dosyalarin ozgun yollari (geri yukleme icin), puan, kutuphane alias'i. Kalici silme yalniz copten ve onayla.
Galeri taramasi, oto silme ve cikti_yolu _cop'u gormez (zincir_ortak.COP). Calisan ya da siradaki zincir / isin kaynagi cope gitmez."""
from core.compatibility import legacy_parameters
import asyncio
import json
import re
import secrets
import shutil
import time
from pathlib import Path

from aiohttp import web

from generation import engine as pipeline_engine
from core import state as runtime_state
from media import references as reference_library
from media.gallery import (
    output_files, job_files, job_was_removed, serve_cover, read_ratings, remove_gallery_entry,
)
from core.state import CIKTI, COP, IS_ADI, ISLER, KAPAK, PUANLAR, resolve_output_path, durum, error_response

KAYIT = "kayit.json"
KAPAK_AD = "_kapak.jpg"
KUTU_ADI = re.compile(r"\d{13}_[0-9a-f]{6}")


def _get_rating(key):
    """Puan cope giderken kayittan cikar (oto silme / galeri gormesin), geri yuklenince geri yazilir."""
    record_data = read_ratings()
    p = record_data.pop(key, None)
    if p is not None:
        PUANLAR.write_text(json.dumps(record_data, ensure_ascii=False, indent=1), encoding="utf-8")
    return p


def _write_rating(key, p):
    if not p:
        return
    record_data = read_ratings()
    record_data[key] = p
    PUANLAR.write_text(json.dumps(record_data, ensure_ascii=False, indent=1), encoding="utf-8")


def _is_protected():
    """Calisan ya da siradaki islerin zincir klasorleri ve kaynak dosyalari (yap'taki yollar): bunlar cope gitmez."""
    isler, paths = set(), set()
    if durum["calisiyor"] and durum["klasor"]:
        isler.add(durum["klasor"])
    for x in [y for y in (runtime_state.cpu_calisan, runtime_state.calisan) if y] + list(runtime_state.sira):
        if x.get("is_"):
            isler.add(x["is_"])
        if isinstance(x.get("yap"), dict):
            for v in x["yap"].values():
                if isinstance(v, str):
                    paths.add(v)
                    if IS_ADI.fullmatch(v):
                        isler.add(v)
    return isler, paths


def _tasi(dosyalar, record):
    """Var olan dosyalari yeni bir cop kutusuna tasir. Biri tasinamazsa (acik dosya) tasinanlar geri konur, OSError yukselir."""
    kutu_id = f"{int(time.time() * 1000)}_{secrets.token_hex(3)}"
    kutu = COP / kutu_id
    kutu.mkdir(parents=True)
    tasinan = []
    try:
        for i, p in enumerate(x for x in dict.fromkeys(dosyalar) if x.exists()):
            target = kutu / f"{i}_{p.name}"
            shutil.move(str(p), str(target))
            tasinan.append({"asil": str(p), "cop": target.name})
    except OSError:
        for t in reversed(tasinan):
            try:
                shutil.move(str(kutu / t["cop"]), t["asil"])
            except OSError as e:
                print("Cop geri alma hatasi:", t["asil"], e)
        shutil.rmtree(kutu, ignore_errors=True)
        raise
    record.update(id=kutu_id, zaman=time.time(), dosyalar=tasinan)
    (kutu / KAYIT).write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    return kutu_id


@legacy_parameters(dosyalar="files")
def _trash_record_path(files, main):
    """Ana dosyanin (onizleme) copteki goreli yolu; klasorun icindeyse <no>_<klasor>/<dosya>."""
    for d in files:
        a = Path(d["asil"])
        if a == main:
            return d["cop"]
        if main.is_relative_to(a):
            return f"{d['cop']}/{main.relative_to(a).as_posix()}"
    return None


@legacy_parameters(yol="path")
def trash_output(path):
    rel = path.relative_to(CIKTI).as_posix()
    if str(path) in _is_protected()[1]:
        raise PermissionError("Bu dosya sıradaki ya da çalışan bir işin kaynağı; iş bitince sil.")
    files, alias = output_files(path)
    alias_deger = None
    if alias:
        with pipeline_engine._KUT_KILIT:
            a = pipeline_engine.read_json(pipeline_engine.GIRDI_ALIAS)
            alias_deger = a.pop(alias, None)
            if alias_deger is not None:
                pipeline_engine.write_json(pipeline_engine.GIRDI_ALIAS, a)
    alias_kayit = [alias, alias_deger] if alias_deger is not None else None
    puan = _get_rating(f"cikti/{rel}")
    try:
        kutu_id = _tasi(files, {"tur": "cikti", "ad": path.name, "kaynak": {"yol": rel}, "video": path.suffix.lower() in (".mp4", ".webm"),
                                   "puan": puan, "alias": alias_kayit})
    except OSError:  # tasinamadi: puan ve alias eski haline
        _write_rating(f"cikti/{rel}", puan)
        _restore_alias(alias_kayit)
        raise
    _write_trash_record(kutu_id, path)
    return kutu_id


def _restore_alias(alias):
    if alias:
        with pipeline_engine._KUT_KILIT:
            a = pipeline_engine.read_json(pipeline_engine.GIRDI_ALIAS)
            a.setdefault(alias[0], alias[1])
            pipeline_engine.write_json(pipeline_engine.GIRDI_ALIAS, a)


def _write_trash_record(conversation_id, main):
    k = trash_record(conversation_id)
    k["ana"] = _trash_record_path(k["dosyalar"], main)
    (COP / conversation_id / KAYIT).write_text(json.dumps(k, ensure_ascii=False, indent=1), encoding="utf-8")


def trash_reference(id_):
    with pipeline_engine._KUT_KILIT:
        path = reference_library.valid_reference_path(id_)
        data = pipeline_engine.read_json(pipeline_engine.KUTUPHANE)
        ref = data.get(id_) if path else None
        if not isinstance(ref, dict) or ref.get("gizli") or ref.get("galeri_cop") or ref.get("kaynak", "girdi") != "girdi":
            raise FileNotFoundError("Referans görsel galeride bulunamadı.")
        # İşler kütüphanedeki dosyaya erişmeye devam eder. Çöp kendi önizleme kopyasını saklar.
        kutu_id = _tasi([], {"tur": "referans", "ad": ref.get("ad") or "Referans görsel",
                             "kaynak": {"referans_id": id_}, "video": False, "ana": path.name,
                             "puan": read_ratings().get(f"referans/{id_}")})
        kutu = COP / kutu_id
        try:
            shutil.copyfile(path, kutu / path.name)
            ref["galeri_cop"] = kutu_id
            pipeline_engine.write_json(pipeline_engine.KUTUPHANE, data)
        except OSError:
            shutil.rmtree(kutu, ignore_errors=True)
            raise
        return kutu_id


@legacy_parameters(ad="name")
def trash_job(name, file=None):
    if name in _is_protected()[0]:
        raise PermissionError("Çalışan ya da sırada bekleyen zincir çöpe atılamaz; önce durdur ya da sıradan çıkar.")
    surumler = sorted((ISLER / name).glob(f"{name}*.mp4"), key=lambda p: p.stat().st_mtime)
    main = ISLER / name / file if file and (ISLER / name / file).exists() else surumler[-1] if surumler else ISLER / name / "baslangic.png"
    puan = _get_rating(f"is/{name}")
    try:
        kutu_id = _tasi([*job_files(name), *pipeline_engine.VIDEOLAR.glob(f"{name}*.mp4")], {"tur": "is", "ad": f"zincir {name}", "kaynak": {"is_": name}, "video": main.suffix == ".mp4", "puan": puan})
    except OSError:
        _write_rating(f"is/{name}", puan)
        raise
    job_was_removed(name)
    _write_trash_record(kutu_id, main)
    return kutu_id


@legacy_parameters(ad="name")
def trash_audio(name, no):
    file = ISLER / name / f"{name}_ses{no}.mp4"
    if not file.exists():
        raise FileNotFoundError("Ses bulunamadı.")
    files = [file, pipeline_engine.VIDEOLAR / file.name, file.with_suffix(".zincir.json"), KAPAK / "is" / name / f"{file.name}.jpg", *(CIKTI / "zincir" / "ses").glob(f"{file.stem}_p*")]
    kutu_id = _tasi(files, {"tur": "ses", "ad": file.name, "kaynak": {"is_": name, "ses": no}, "video": True, "puan": None})
    _write_trash_record(kutu_id, file)
    return kutu_id


def trash_record(conversation_id):
    if not KUTU_ADI.fullmatch(conversation_id or ""):
        return None
    path = COP / conversation_id / KAYIT
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def list_trash():
    items = []
    for k in sorted(COP.glob(f"*/{KAYIT}"), reverse=True) if COP.is_dir() else []:
        d = trash_record(k.parent.name)
        if d:
            items.append({x: d.get(x) for x in ("id", "tur", "ad", "kaynak", "video", "puan", "zaman")} |
                         {"adet": 1 if d["tur"] == "referans" else len(d["dosyalar"])})
    return items


def restore_trash_item(conversation_id):
    """Dosyalar ozgun yerlerine doner. Yerinde ayni adli dosya varsa hic biri tasinmaz (uzerine yazilmaz)."""
    k = trash_record(conversation_id)
    if not k:
        raise FileNotFoundError("Çöpte bulunamadı.")
    kutu = COP / conversation_id
    if k["tur"] == "ses" and not (ISLER / k["kaynak"]["is_"] / "is.json").exists():
        raise FileExistsError("Bu sesin zinciri yerinde değil; önce zinciri geri yükle.")
    cakisan = [d["asil"] for d in k["dosyalar"] if Path(d["asil"]).exists()]
    if cakisan:
        raise FileExistsError(f"Yerinde aynı adlı dosya var: {Path(cakisan[0]).name}")
    for d in k["dosyalar"]:
        source = kutu / d["cop"]
        if source.exists():
            Path(d["asil"]).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source), d["asil"])
    if k["tur"] == "cikti":
        _write_rating(f"cikti/{k['kaynak']['yol']}", k.get("puan"))
        _restore_alias(k.get("alias"))
    elif k["tur"] == "is":
        _write_rating(f"is/{k['kaynak']['is_']}", k.get("puan"))
    elif k["tur"] == "referans":
        id_ = k["kaynak"]["referans_id"]
        with pipeline_engine._KUT_KILIT:
            data = pipeline_engine.read_json(pipeline_engine.KUTUPHANE)
            ref = data.get(id_)
            if not isinstance(ref, dict) or not reference_library.valid_reference_path(id_):
                raise FileNotFoundError("Kütüphanedeki referans görsel bulunamadı.")
            if ref.get("galeri_cop") == conversation_id:
                del ref["galeri_cop"]
                pipeline_engine.write_json(pipeline_engine.KUTUPHANE, data)
    shutil.rmtree(kutu, ignore_errors=True)
    return k


def permanently_delete(conversation_id):
    if not trash_record(conversation_id):
        raise FileNotFoundError("Çöpte bulunamadı.")
    remove_gallery_entry(COP / conversation_id)


# ---------- HTTP ----------
async def trash_request(req):
    """Galeriden silme: cope tasir, onaysiz. {yol} | {is_[, dosya]} | {is_, ses}. Doner: {ok, cop: kutu id} (Ctrl+Z geri yukler)."""
    g = await req.json()
    try:
        if "referans_id" in g:
            kutu_id = await asyncio.to_thread(trash_reference, g["referans_id"])
        elif "is_" in g:
            name = g["is_"]
            if not IS_ADI.fullmatch(name) or not (ISLER / name).is_dir():
                return error_response("İş bulunamadı.", 404)
            if "ses" in g:
                kutu_id = await asyncio.to_thread(trash_audio, name, int(g["ses"]))
            else:
                kutu_id = await asyncio.to_thread(trash_job, name, g.get("dosya"))
        else:
            path = resolve_output_path(g.get("yol", ""))
            if not path:
                return error_response("Dosya bulunamadı.", 404)
            kutu_id = await asyncio.to_thread(trash_output, path)
    except PermissionError as e:
        return error_response(str(e), 409)
    except FileNotFoundError as e:
        return error_response(str(e), 404)
    except OSError as e:
        return error_response(f"Çöpe taşınamadı (dosya açık olabilir): {e}", 409)
    return web.json_response({"ok": True, "cop": kutu_id})


async def list_trash_request(request):
    return web.json_response(await asyncio.to_thread(list_trash))


async def restore_trash_request(req):
    """{idler: [...]} geri yukler; {hepsi: true} cobun tamami. Her biri ayri; biri hata verirse digerleri devam eder."""
    g = await req.json()
    idler = [x["id"] for x in await asyncio.to_thread(list_trash)] if g.get("hepsi") else g.get("idler") or []
    tamam, hatalar = 0, []
    for i in idler:
        try:
            await asyncio.to_thread(restore_trash_item, i)
            tamam += 1
        except OSError as e:
            hatalar.append(str(e))
    return web.json_response({"ok": not hatalar, "tamam": tamam, "hatalar": hatalar})


async def delete_trash_request(req):
    """Kalici silme: {idler: [...]} ya da {hepsi: true} (cobu bosalt). Onayi sayfa sorar."""
    g = await req.json()
    idler = [x["id"] for x in await asyncio.to_thread(list_trash)] if g.get("hepsi") else g.get("idler") or []
    tamam, hatalar = 0, []
    for i in idler:
        try:
            await asyncio.to_thread(permanently_delete, i)
            tamam += 1
        except OSError as e:
            hatalar.append(str(e))
    return web.json_response({"ok": not hatalar, "tamam": tamam, "hatalar": hatalar})


async def trash_cover(req):
    """Coptaki ogenin kucuk resmi (320 px JPG, kutunun icinde)."""
    kutu_id = req.match_info["id"]
    k = trash_record(kutu_id)
    if not k or not k.get("ana"):
        raise web.HTTPNotFound()
    kutu = COP / kutu_id
    main = (kutu / k["ana"]).resolve()
    if not main.is_relative_to(kutu.resolve()) or not main.is_file():
        raise web.HTTPNotFound()
    return await serve_cover(main, kutu / KAPAK_AD)


async def trash_file(req):
    """Coptaki ogenin kendisi (perdede buyuk bakmak icin)."""
    kutu_id = req.match_info["id"]
    k = trash_record(kutu_id)
    if not k or not k.get("ana"):
        raise web.HTTPNotFound()
    kutu = COP / kutu_id
    main = (kutu / k["ana"]).resolve()
    if not main.is_relative_to(kutu.resolve()) or not main.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(main)


def routes():
    return [
        web.post("/api/sil", trash_request),
        web.get("/api/cop", list_trash_request),
        web.post("/api/cop_geri", restore_trash_request),
        web.post("/api/cop_sil", delete_trash_request),
        web.get("/cop/kapak/{id}", trash_cover),
        web.get("/cop/dosya/{id}", trash_file),
    ]

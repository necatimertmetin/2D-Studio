"""Zincir referans gorselleri: paylasilan dosya kimlikleri, onizleme ve eski is adlari."""
from core.compatibility import legacy_parameters
import hashlib
import os
import re
import time

from PIL import Image, ImageOps

from generation import engine as pipeline_engine

KOK = pipeline_engine.KOK
GIRDI = KOK / "input" / "zincir"
LIB = pipeline_engine.LIB
KAPAK = KOK / "user" / "zincir_kapak" / "kutuphane"
DURUM = KOK / "user" / "zincir_kutuphane_durum.json"
ISLER = KOK / "zincir_isler"
KUTUPHANE_ID = re.compile(r"[0-9a-f]{40}")


def find_reference_id(image_bytes):
    return hashlib.sha1(image_bytes).hexdigest()


def reference_path(id_):
    return LIB / f"{id_}.png"


def valid_reference_path(id_):
    if isinstance(id_, str) and KUTUPHANE_ID.fullmatch(id_):
        p = reference_path(id_)
        if p.is_file():
            return p


@legacy_parameters(ad="name", kaynak="source", zaman="timestamp")
def add_reference(image_bytes, name="", source="girdi", kullan=False, kaynak_yol=None, timestamp=None):
    """Görseli kütüphaneye ekler (aynı içerik tek kopya); id döndürür. kullan=True: bir işe verildi, kullanım sayısı artar."""
    return pipeline_engine.add_to_library(image_bytes, source, name, yol=kaynak_yol, kullan=kullan, zaman=timestamp)


def list_references(galeri=False):
    output = []
    for i, k in pipeline_engine.read_json(pipeline_engine.KUTUPHANE).items():
        if not isinstance(k, dict) or k.get("gizli") or not reference_path(i).is_file():
            continue
        if galeri and (k.get("galeri_cop") or k.get("kaynak", "girdi") != "girdi"):
            continue
        output.append({"id": i, "ad": k.get("ad", ""), "etiket": k.get("etiket", []), "kullanim": k.get("sayi", 0),
                      "ekleme": k.get("eklendi", 0), "son": k.get("son", 0), "kaynak": k.get("kaynak", "girdi"), "boyut": k.get("boyut"), "t2i": bool(k.get("t2i")), "grup": k.get("grup", "")})
    output.sort(key=lambda k: k["son"] or k["ekleme"], reverse=True)
    return output


def update_reference(id_, **alanlar):
    with pipeline_engine._KUT_KILIT:
        data = pipeline_engine.read_json(pipeline_engine.KUTUPHANE)
        k = data.get(id_)
        if not isinstance(k, dict):
            return False
        if "ad" in alanlar:
            k["ad"] = str(alanlar["ad"]).strip()[:60]
        if "etiket" in alanlar:
            k["etiket"] = [str(e).strip()[:24] for e in alanlar["etiket"] if str(e).strip()][:12]
        if "grup" in alanlar:  # elle verilen grup adi (ornek: ayni kisi/seri); eslestirmeyi kullanici yapar
            k["grup"] = str(alanlar["grup"] or "").strip()[:40]
        if alanlar.get("t2i") is True:  # yalniz dogrulanmis damga eklenir; geri alinmaz
            k["t2i"] = True
        if alanlar.get("kaynak") in ("girdi", "uretilen"):
            k["kaynak"] = alanlar["kaynak"]
        pipeline_engine.write_json(pipeline_engine.KUTUPHANE, data)
    return True


def remove_reference(id_):
    """Yalnız kaydı gizler; dosya diskte kalır (işler ve eski çıktılar ona bağlı olabilir)."""
    with pipeline_engine._KUT_KILIT:
        data = pipeline_engine.read_json(pipeline_engine.KUTUPHANE)
        k = data.get(id_)
        if not isinstance(k, dict):
            return False
        k["gizli"] = True
        pipeline_engine.write_json(pipeline_engine.KUTUPHANE, data)
    return True


def reference_thumbnail(id_, en=240):
    p = reference_path(id_)
    if not p.is_file():
        return None
    KAPAK.mkdir(parents=True, exist_ok=True)
    k = KAPAK / f"{id_}_{en}.jpg"
    if not k.is_file():
        with Image.open(p) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((en, en))
            im.save(k, quality=82)
    return k


@legacy_parameters(ad="name")
def resolve_reference(name):
    """input/zincir/<ad> dosyasının gerçek yolu: dosya varsa o, yoksa takma ad tablosundaki kütüphane dosyası; yoksa None."""
    p = GIRDI / name
    if p.is_file():
        return p
    id_ = pipeline_engine.read_json(pipeline_engine.GIRDI_ALIAS).get(name)
    return reference_path(id_) if id_ and reference_path(id_).is_file() else None


@legacy_parameters(ad="name")
def remove_alias(name):
    with pipeline_engine._KUT_KILIT:
        a = pipeline_engine.read_json(pipeline_engine.GIRDI_ALIAS)
        if a.pop(name, None) is not None:
            pipeline_engine.write_json(pipeline_engine.GIRDI_ALIAS, a)


def import_reference():
    """İlk açılışta mevcut girdi görsellerini (input/zincir/*.png, zincir_isler/*/baslangic.png) kütüphaneye alır; bir kez çalışır.
    Dosyalar kopyalanmaz, sabit bağlantı olur; kullanım sayısı artmaz, tarih dosya zamanıdır."""
    if pipeline_engine.read_json(DURUM).get("ice_alindi"):
        return 0
    adaylar = sorted(GIRDI.glob("*.png"), key=lambda f: f.stat().st_mtime)
    if ISLER.is_dir():
        adaylar += sorted(ISLER.glob("*/baslangic.png"), key=lambda f: f.stat().st_mtime)
    n = 0
    girdiler = {find_reference_id(f.read_bytes()) for f in GIRDI.glob("*.png") if not f.name.endswith("_baslangic.png")}
    for f in adaylar:
        try:
            # zincir_isler/*/baslangic.png çoğunlukla zincirin kendi ürettiği kare; yüklenen girdilerle eşleşmiyorsa "uretilen" sayılır
            source = "girdi" if f.parent == GIRDI or find_reference_id(f.read_bytes()) in girdiler else "uretilen"
            add_reference(f.read_bytes(), kaynak=source, kaynak_yol=f, zaman=f.stat().st_mtime)
            n += 1
        except OSError:
            continue
    pipeline_engine.write_json(DURUM, dict(pipeline_engine.read_json(DURUM), ice_alindi=True))
    return n


def migrate_legacy_names(min_yas=3 * 3600):
    """input/zincir/duzenle_*.png dosyalarını kütüphaneye bağlar, ismi takma ada çevirir; isimli dosya _yedek/eski_girdi_isimleri'ne
    TAŞINIR (silinmez). Yeni yazılan (çalışan işin) dosyalarına dokunmaz."""
    target = KOK / "_yedek" / "eski_girdi_isimleri"
    n = 0
    for f in sorted(GIRDI.glob("duzenle_*.png")):
        try:
            if time.time() - f.stat().st_mtime < min_yas:
                continue
            id_ = add_reference(f.read_bytes(), kaynak="girdi", kaynak_yol=f, zaman=f.stat().st_mtime)
            with pipeline_engine._KUT_KILIT:
                a = pipeline_engine.read_json(pipeline_engine.GIRDI_ALIAS)
                a[f.name] = id_
                pipeline_engine.write_json(pipeline_engine.GIRDI_ALIAS, a)
            target.mkdir(parents=True, exist_ok=True)
            os.replace(f, target / f.name)
            n += 1
        except OSError:
            continue
    return n


def startup_maintenance():
    import_reference()
    return migrate_legacy_names()

"""Zincir Web'in LoRA listeleri: Wan HIGH/LOW ciftleri, gorsel (Krea) LoRA'lari, kart notlari/tetikleri ve Qwen'in secebilecegi kisi LoRA'lari.
(LoRA egitimi ayri: zincir_lora.py.) studio_server.py bolme 6. adim (2026-11-25), yalniz tasima; studio_server'i import etmez."""
import asyncio
import json
import os

from aiohttp import web

from generation import engine as pipeline_engine
from core.state import error_response
from lora.paths import H3_LORALAR, KREA_LORA_GRUPLARI, LORALAR


LORA_NOTLAR = pipeline_engine.KOK / "user" / "zincir_lora_notlar.json"  # {ad: {not, tetik}}, karttan duzenlenir


def lora_notes():
    return json.loads(LORA_NOTLAR.read_text(encoding="utf-8")) if LORA_NOTLAR.exists() else {}


# Cip paketleri (2026-12-01): ek hazir ek dosyalari; ana notlar dosyasina yazilmaz, sadece listede birlestirilir.
# Bicim: {"ad", "aciklama", "aktif": true, "loralar": {"<lora adi>": {"hazirlar": [...], "birlesimler": [...]}}}. "aktif": false
# ya da adi "_" ile baslayan dosya atlanir. Ana dosyada ayni ad ya da metinli cip varsa paketteki atlanir (calisan cip ezilmez).
# birlesimler (Studio, 2026-12-01): iki hazir eki (a, b: ad) tek cumleye birlestiren tarif:
# {a, b, ad, emoji, metin, neden, grup?, yer?, sira?, degis?, tek?, etiket?, denenmedi?}; grup/yer/sira verilmezse a'nin ki.
CIP_PAKETLERI = pipeline_engine.KOK / "user" / "zincir_cip_paketleri"


def chip_bundles():
    """[{dosya, ad, aciklama, aktif, sayi, birlesim, hata}] ve {lora adi: {hazirlar, birlesimler}} (sadece aktif paketlerden)."""
    items, ekler = [], {}
    for p in sorted(CIP_PAKETLERI.glob("*.json")) if CIP_PAKETLERI.is_dir() else []:
        if p.name.startswith("_"):
            continue
        try:
            pk = json.loads(p.read_text(encoding="utf-8"))
            loras = pk.get("loralar") or {}
        except (OSError, ValueError, AttributeError) as e:
            items.append({"dosya": p.name, "ad": p.stem, "aktif": False, "sayi": 0, "hata": str(e)[:200]})
            continue
        aktif, ad = pk.get("aktif", True) is not False, pk.get("ad") or p.stem
        sayi = birlesim = 0
        for lora, v in loras.items():
            hz = [{**h, "paket": ad} for h in (v or {}).get("hazirlar") or [] if isinstance(h, dict) and h.get("ad") and h.get("metin")]
            br = [{**b, "paket": ad} for b in (v or {}).get("birlesimler") or []
                  if isinstance(b, dict) and all(b.get(k) for k in ("a", "b", "ad", "metin"))]
            sayi, birlesim = sayi + len(hz), birlesim + len(br)
            if aktif:
                e = ekler.setdefault(lora, {"hazirlar": [], "birlesimler": []})
                e["hazirlar"].extend(hz)
                e["birlesimler"].extend(br)
        items.append({"dosya": p.name, "ad": ad, "aciklama": pk.get("aciklama", ""), "aktif": aktif, "sayi": sayi, "birlesim": birlesim})
    return items, ekler


def merge_presets(main, attachments):
    """Ana hazirlarin sirasi korunur; paket cipi kendi grubunun son cipinin arkasina girer (grup basliklari bolunmesin).
    Ana dosyada (ya da onceki pakette) ayni ad/metin varsa atlanir."""
    sonuc = list(main)
    for h in attachments:
        if any(x["ad"] == h["ad"] or x["metin"] == h["metin"] for x in sonuc):
            continue
        last = max((i for i, x in enumerate(sonuc) if (x.get("grup") or "") == (h.get("grup") or "")), default=len(sonuc) - 1)
        sonuc.insert(last + 1, h)
    return sonuc


def list_loras():
    """H3 LoRA'lari; video secicisinin high/low arayuzunu korur."""
    notlar = lora_notes()
    return [
        {"ad": p.stem, "high": p.name, "low": p.name, "taban": "MiniMax",
         "not": n.get("not", ""), "tetik": n.get("tetik", ""),
         "varsayilan_guc": n.get("varsayilan_guc")}
        for p in sorted(H3_LORALAR.glob("*.safetensors"))
        if p.is_file()
        for n in (notlar.get(p.stem, {}),)
    ]


def list_image_loras():
    """Secilebilir Krea LoRA'lari. Duzenleme agirliklari krea/edit altinda durur."""
    notlar, result = lora_notes(), []
    _, paket_ekleri = chip_bundles()
    for grup in KREA_LORA_GRUPLARI:
        for p in sorted((LORALAR / "krea" / grup).glob("*.safetensors")):
            if not p.is_file():
                continue
            n = notlar.get(p.stem, {})
            paket = paket_ekleri.get(p.stem, {})
            result.append({
                "dosya": p.name, "ad": p.stem, "taban": "Krea", "grup": grup,
                "not": n.get("not", ""), "tetik": n.get("tetik", ""),
                "varsayilan_guc": n.get("varsayilan_guc"),
                **({"karakter": n.get("karakter")} if grup == "character" else {}),
                "hazirlar": merge_presets(n.get("hazirlar") or [], paket.get("hazirlar", [])),
                "birlesimler": [*(n.get("birlesimler") or []), *paket.get("birlesimler", [])],
            })
    return result


async def list_image_loras_request(request):
    return web.json_response(await asyncio.to_thread(list_image_loras))


async def list_loras_request(request):
    return web.json_response(await asyncio.to_thread(list_loras))


async def update_lora_notes(req):
    g = await req.json()
    notlar = lora_notes()
    ad = g["ad"]
    record_data = {**notlar.get(ad, {}), "not": g.get("not", "").strip(), "tetik": g.get("tetik", "").strip()}
    if "karakter" in g:
        if not any(p.stem == ad for p in (LORALAR / "krea" / "character").glob("*.safetensors")):
            return error_response("Karakter profili sadece karakter LoRA'larinda duzenlenebilir.")
        profil = g["karakter"]
        if not isinstance(profil, dict) or any(not isinstance(profil.get(k), str) for k in ("ad", "gorunum")):
            return error_response("Karakter profili ad ve gorunum metni icermeli.")
        isim, gorunum = profil["ad"].strip(), profil["gorunum"].strip()
        if len(isim) > 80 or len(gorunum) > 1200:
            return error_response("Karakter adi en cok 80, gorunum metni 1200 karakter olabilir.")
        if isim or gorunum:
            record_data["karakter"] = {"ad": isim, "gorunum": gorunum}
        else:
            record_data.pop("karakter", None)
    notlar[ad] = record_data
    LORA_NOTLAR.write_text(json.dumps(notlar, ensure_ascii=False, indent=1), encoding="utf-8")
    return web.json_response({"ok": True})


async def open_lora_folder(req):
    if req.remote not in ("127.0.0.1", "::1"):
        return error_response("Klasör sadece bu PC'de açılabilir.", 403)
    os.startfile(LORALAR)
    return web.json_response({"ok": True})


def chat_character_loras():
    """Tetik kelimesi kayitli karakter LoRA'lari."""
    return {l["ad"]: {"dosya": l["dosya"], "tetik": l["tetik"], "guc": l.get("varsayilan_guc") or 1.0,
                       "karakter": l.get("karakter")}
            for l in list_image_loras() if l["grup"] == "character" and l["tetik"]}


def chat_extra_loras():
    """Krea stil, kiyafet ve konsept LoRA'lari."""
    return {l["ad"]: {"dosya": l["dosya"], "guc": l.get("varsayilan_guc") or 1.0, "not": l.get("not") or ""}
            for l in list_image_loras() if l["grup"] != "character"}

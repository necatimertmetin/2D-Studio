"""2D'nin metinden gorsel islerini toplu JSON yoluyla yazmasi (kullanıcı, 2026-12-08).

Sohbet ajani bir "metinden gorsel" istegi cikarinca (do=image, kaynak gorsel yok) o eylemler tek tek siraya gitmez:
ayri bir "toplu yazici" cagrisi rehberi (docs/batch-image-guide.md) sistem talimati olarak alir ve Zincir'in toplu
API'sinin JSON'unu yazar. llama-server ciktiyi JSON semasina zorlar: boyut zorunlu ve yalniz gecerli anahtarlar,
LoRA dosya adi yalniz kurulu Krea LoRA'lari (uydurma ad / eksik uzanti olamaz). Onaylaninca /api/duzenle_toplu'ya gider
(Karakter LoRA'sinin kendiliginden eklenmesi, MP vb. kurallar orada).

Prompt uzunlugu bonkor: her prompt 5000 karaktere kadar. Sinir PROMPT BASINA; JSON'un tamami bundan cok uzun olabilir.
Semada karakter siniri yok (llama.cpp grammar'i buyuk sayida tekrarla sisiyor); 5000'i asan prompt kodda kirpilir.
"""
from core.compatibility import legacy_parameters
import json
import re
import uuid

from generation import engine as pipeline_engine
from translator import LLM_SECIM
from twod.prompts import read_prompt
from llm.chat import extract_json, stream_chat_reply
from lora.catalog import list_image_loras
from core.state import kut_ajan

REHBER = pipeline_engine.PROJE / "docs" / "batch-image-guide.md"
BOYUTLAR = ["16:9", "9:16", "4:3", "3:4", "1:1", "2:3", "3:2", "21:9", "9:21", "16:3"]  # rehberdeki anahtarlar; MP arayuzden
PARTI = 3  # bir cagrida yazilan tarif: 3 x ~1000 token uzun prompt + rehber (~6k) 16k baglama sigar
PROMPT_MAX = 20000
TOKEN_TARIF = 1500
SICAKLIK = 0.7


def is_enabled():
    """Ayar: 2D'nin metinden gorselleri toplu JSON ile yazmasi. Varsayilan acik."""
    try:
        return bool(json.loads(LLM_SECIM.read_text(encoding="utf-8")).get("toplu_json", True))
    except (OSError, ValueError):
        return True


def configure(enabled):
    try:
        v = json.loads(LLM_SECIM.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        v = {}
    v["toplu_json"] = bool(enabled)
    LLM_SECIM.write_text(json.dumps(v), encoding="utf-8")


def hedef_mi(e):
    """Toplu yola gidecek eylem: metinden gorsel (kaynak gorsel yok), Krea."""
    return (isinstance(e, dict) and e.get("do") == "image" and e.get("no") is None and e.get("ref") is None
            and str(e.get("model") or "krea") in ("krea", "zimage") and bool(str(e.get("prompt") or "").strip()))


@legacy_parameters(loralar="loras")
def schema(loras, n):
    tarif = {"type": "object", "properties": {
        "prompt": {"type": "string"},
        "boyut": {"type": "string", "enum": BOYUTLAR},
        "adet": {"type": "integer"},
        "loralar": {"type": "array", "items": {"type": "object", "properties": {
            "dosya": {"type": "string", "enum": loras}, "guc": {"type": "number"}},
            "required": ["dosya", "guc"], "additionalProperties": False}}},
        "required": ["prompt", "boyut", "adet", "loralar"], "additionalProperties": False}
    return {"type": "object", "properties": {"isler": {"type": "array", "items": tarif, "minItems": n, "maxItems": n}},
            "required": ["isler"], "additionalProperties": False}


def _sahne_metni(scenes):
    lines = []
    for i, e in enumerate(scenes, 1):
        extra = []
        if e.get("aspect"):
            extra.append(f"suggested aspect {e['aspect']}")
        if e.get("count"):
            extra.append(f"count {e['count']}")
        if e.get("lora"):
            extra.append(f"person LoRA {e['lora']}")
        for x in e.get("extra_loras") or []:
            if isinstance(x, dict) and x.get("name"):
                extra.append(f"extra LoRA {x['name']}" + (f" {x['strength']}" if "strength" in x else ""))
        lines.append(f"Scene {i}{' (' + ', '.join(extra) + ')' if extra else ''}:\n{str(e.get('prompt') or '').strip()}")
    return "\n\n".join(lines)


@legacy_parameters(sahne="scene")
def _clean_prompt(x, scene, valid):
    # Gemma bazen promptun sonuna 'loras: [{"dosya": ...}]' yaziyor (2026-12-08 denemesi): Krea'ya gitmesin
    prompt = re.split(r"\s*\b(?:loras?|loralar)\s*:\s*\[", str(x.get("prompt") or ""), maxsplit=1, flags=re.I)[0].strip()
    prompt = prompt[:PROMPT_MAX] or str(scene.get("prompt") or "").strip()[:PROMPT_MAX]
    try:
        count = min(50, max(1, int(x.get("adet") or scene.get("count") or 1)))
    except (TypeError, ValueError):
        count = 1
    loralar = []
    for l in x.get("loralar") or []:
        if isinstance(l, dict) and l.get("dosya") in valid and all(l["dosya"] != y["dosya"] for y in loralar):
            try:
                loralar.append({"dosya": l["dosya"], "guc": round(min(3.0, max(-3.0, float(l.get("guc", 0.8)))), 2)})
            except (TypeError, ValueError):
                pass
    size = x.get("boyut") if x.get("boyut") in BOYUTLAR else "9:16"
    return {"prompt": prompt, "boyut": size, "adet": count, "loralar": loralar}


@legacy_parameters(adim="step")
def generate_prompt(c, istek_tr, istek_en, scenes, step=None):
    """c: acik cevirici (GPU). sahneler: ajanin metinden gorsel eylemleri. [{prompt, boyut, adet, loralar}] dondurur."""
    rehber = REHBER.read_text(encoding="utf-8")
    loras = [l["dosya"] for l in list_image_loras() if "realism_engine" not in l["dosya"]]
    gecerli = set(loras)
    isler = []
    for i in range(0, len(scenes), PARTI):
        parti = scenes[i:i + PARTI]
        if step:
            step(f"Toplu JSON yazıyor: {i + 1}–{i + len(parti)} / {len(scenes)}")
        kullanici = (f"User request: {istek_tr}" + (f"\n(English machine translation: {istek_en})" if istek_en and istek_en != istek_tr else "")
                     + f"\n\nScenes to write ({len(parti)}):\n\n" + _sahne_metni(parti))
        mesajlar = [{"role": "system", "content": rehber + read_prompt("bulk_image").format(n=len(parti))}, {"role": "user", "content": kullanici}]
        raw = stream_chat_reply(c, mesajlar, SICAKLIK, TOKEN_TARIF * len(parti) + 300, schema=schema(loras, len(parti)))
        v = extract_json(raw) or {}
        gelen = v.get("isler") if isinstance(v.get("isler"), list) else []
        if kut_ajan.get("son_bitis") == "length":
            raise RuntimeError("Toplu JSON token sınırında kesildi; daha az sahne iste.")
        for j, scene in enumerate(parti):
            x = gelen[j] if j < len(gelen) and isinstance(gelen[j], dict) else {}
            isler.append(_clean_prompt(x, scene, gecerli))
    return isler


def exact_prompt(scenes, kisi, attachments):
    """"çiz" kisayolu (kullanıcı, 2026-12-08): LLM'e yeniden yazdirmadan, gorulen prompt aynen toplu ise olur.
    kisi: {ad: {dosya, guc}} kisi LoRA'lari; ekler: {ad: {dosya, guc}} ek LoRA'lar. Yalniz 2D'nin sectigi LoRA'lar girer."""
    isler = []
    for e in scenes:
        oran = str(e.get("aspect") or "").strip()
        size = oran if oran in BOYUTLAR else "9:16"
        try:
            count = min(50, max(1, int(e.get("count") or 1)))
        except (TypeError, ValueError):
            count = 1
        loralar = []
        k = kisi.get(str(e.get("lora") or "").strip().removesuffix(".safetensors"))
        if k:
            loralar.append({"dosya": k["dosya"], "guc": k["guc"]})
        for x in e.get("extra_loras") or []:
            m = attachments.get(x.get("name")) if isinstance(x, dict) else None
            if m and all(l["dosya"] != m["dosya"] for l in loralar):
                loralar.append({"dosya": m["dosya"], "guc": x.get("strength", m["guc"])})
        isler.append({"prompt": str(e.get("prompt") or "").strip()[:PROMPT_MAX], "boyut": size, "adet": count, "loralar": loralar})
    return isler


def kart(isler, request):
    """Sohbetteki oneri karti; onaylaninca kut_eylem_ic "toplu_image" isleri /api/duzenle_toplu'ya yollar."""
    toplam = sum(x["adet"] for x in isler)
    detay = "\n\n".join(
        f"{i}. {x['boyut']} · {x['adet']} adet" + (" · " + ", ".join(f"{l['dosya'].removesuffix('.safetensors')} {l['guc']:g}" for l in x["loralar"]) if x["loralar"] else "")
        + f" · {len(x['prompt'])} karakter\n{x['prompt']}" for i, x in enumerate(isler, 1))
    return {"id": uuid.uuid4().hex[:10], "eylem": {"do": "toplu_image", "isler": isler}, "durum": "bekliyor", "no_id": None, "ref_id": None,
            "idler": [], "istek": request, "ozet": f"Toplu görsel · {len(isler)} tarif · {toplam} görsel", "detay": detay}

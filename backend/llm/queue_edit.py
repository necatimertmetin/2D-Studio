"""Qwen'in sirada bekleyen gorsel islerini duzenlemesi (kullanıcı, 2026-11-25).

Mesajda "sira/kuyruk" gecince Qwen siradaki isleri S1, S2... numaralariyla gorur (sira_metni; sayfadaki sira numarasiyla ayni).
"queue_edit" eylemi: {"do": "queue_edit", "edits": [{"job": "S1" | "all", "aspect": ..., "append": ..., "prompt": ..., "remove": true}]}
- append: promptun sonuna eklenen cumle (kod ekler; Qwen promptu bastan yazip bozmasin diye "hepsine sunu ekle" boyle yapilir)
- prompt: promptu tamamen degistirir (yalniz acikca istenince)
- aspect: yalniz metinden gorsel (krea t2i) ve k2e islerinde; gorselden krea i2i'de oran giris gorselinden gelir
- remove: isi siradan cikarir
Yalniz gorsel isleri (yap.ad == "duzenle"); zincir/video isleri ve kullanicinin "Yeni'de duzenle"de tuttugu isler degismez.
S numaralari oneride sira id'sine cevrilir; uygularken is baslamis ya da cikmissa atlanir. studio_server'i import etmez."""
from core.compatibility import legacy_parameters
import re

from generation import engine as pipeline_engine
from core import state as runtime_state
from llm.chat import ORAN_QWEN, extract_json, append_chat_step, stream_chat_reply, ratio_key
from twod.prompts import read_prompt
from lora.catalog import chat_extra_loras
from jobs.queue import get_queued_job, save_queue


def clean_extra_loras(items):
    """Qwen'in "extra_loras" alani -> [{"name", "strength"?}] (bicim temizligi; ad kontrolu kullanan yerde). qwen_eylem de bunu kullanir."""
    output = []
    for x in items if isinstance(items, list) else []:
        if isinstance(x, str):
            x = {"name": x}
        if not isinstance(x, dict) or not str(x.get("name") or "").strip():
            continue
        g = {"name": str(x["name"]).strip().removesuffix(".safetensors")[:80]}
        try:
            g["strength"] = round(min(3.0, max(-3.0, float(x["strength"]))), 2)
        except (KeyError, TypeError, ValueError, OverflowError):
            pass
        output.append(g)
    return output[:6]

# kut_sade (ASCII) metinde aranir: "sıradakiler", "kuyruktaki", "bekleyen işler"
SIRA_KELIME = re.compile(r"\b(?:sira(?:da|daki|dakiler\w*|dakileri|yi|ya|nin)\b|kuyruk\w*|queue\w*|bekleyen\w*)")
# 2026-11-25: 5+ iste tam promptlar baglami (16k) dolduruyordu. Liste kisa; mesajda adi gecen is ("S3") tam gider.
PROMPT_KISA, PROMPT_TAM = 220, 1500
# "oranlari revize et": ajan yerine 4'erli kucuk Qwen cagrilari (oran_toplu); sira ne kadar uzun olursa olsun baglam sabit
ORAN_KELIME = re.compile(r"\b(?:oran\w*|aspect\w*|en\s*boy\w*|boyut\w*)")
ORAN_PARTI, ORAN_METIN = 4, 700


def is_image_job(x):
    return isinstance(x.get("yap"), dict) and x["yap"].get("ad") == "duzenle"


def ratio_can_change(yap):
    return yap.get("png") is None or yap.get("model") in pipeline_engine.KREA2EDIT


def numaralar():
    return {f"S{i}": x for i, x in enumerate(runtime_state.sira, 1)}


def queue_text(sade=""):
    """Qwen'e giden sira listesi (Ingilizce). sade: kut_sade(mesaj); adi gecen islerin promptu tam gider."""
    tam = {f"S{n}" for n in re.findall(r"\bs\s*(\d+)\b", sade)}
    lines = []
    for no, x in numaralar().items():
        if not is_image_job(x):
            lines.append(f"{no}: {x['tur']} job (cannot be edited)")
            continue
        y = x["yap"]
        kind = "text-to-image" if y.get("png") is None else "image edit (aspect follows the source image)" if not ratio_can_change(y) else "image edit"
        lora = ", LoRA " + ", ".join(str(a).removesuffix(".safetensors") for a, _ in y["loralar"]) if y.get("loralar") else ""
        tut = " (the user is editing it now: do not change)" if x.get("tut") else ""
        lines.append(f"{no}: {kind}, model {y.get('model')}, aspect {y.get('boyut')}{lora}{tut}\n   prompt: {kisalt(y.get('prompt'), PROMPT_TAM if no in tam else PROMPT_KISA)}")
    return ("Queue (jobs waiting to run, first runs first; change them only with a queue_edit action):\n" + "\n".join(lines)
            if lines else "Queue: empty.")


@legacy_parameters(metin="text")
def kisalt(text, sinir):
    text = " ".join(str(text or "").split())
    return text if len(text) <= sinir else text[:sinir].rsplit(" ", 1)[0] + " …"


def is_batch_ratio_request(plain, izin):
    """Mesaj siradaki islerin oranini degistirmek mi istiyor (acik istekle)."""
    return izin and bool(SIRA_KELIME.search(plain)) and bool(ORAN_KELIME.search(plain))


def select_ratio(c, request, prompts, cpu=False):
    """promptlar: [(ad, prompt)]. Her prompt icin orani ORAN_PARTI'lik gruplarla Qwen'e sorar (c: acik cevirici).
    {ad: oran anahtari}; alinamayan ad sozlukte olmaz. Sira isleri ve Krea yazicisinin secenekleri ayni yoldan gecer."""
    result = {}
    for i in range(0, len(prompts), ORAN_PARTI):
        parti = prompts[i:i + ORAN_PARTI]
        append_chat_step(f"Oranlara bakıyor: {', '.join(n for n, _ in parti)}", [], gecici=True)
        schema = {"type": "object", "properties": {"aspects": {"type": "object", "properties": {
            n: {"type": "string", "enum": ORAN_QWEN} for n, _ in parti}, "required": [n for n, _ in parti], "additionalProperties": False}},
            "required": ["aspects"], "additionalProperties": False}
        # mevcut oran gosterilmez: "(now 3:4)" gorunce Qwen hep ayni orani geri yaziyordu (2026-11-25)
        text = f"User request: {request}\n\n" + "\n".join(f"{n}: {kisalt(p, ORAN_METIN)}" for n, p in parti)
        raw = stream_chat_reply(c, [{"role": "system", "content": read_prompt("aspect")}, {"role": "user", "content": text}], 0.2, 200, cpu, schema=schema)
        oranlar = (extract_json(raw) or {}).get("aspects") or {}
        result.update({n: ratio_key(oranlar[n]) for n, _ in parti if ratio_key(oranlar.get(n))})
    return result


def batch_ratio_changes(c, request, cpu=False):
    """Oran degisebilen isleri ORAN_PARTI'lik gruplarla Qwen'e sorar (c: acik cevirici), sonucu uygular. Turkce satirlar dondurur."""
    isler = [(n, x) for n, x in numaralar().items() if is_image_job(x) and not x.get("tut") and ratio_can_change(x["yap"])]
    if not isler:
        return ["Sırada oranı değişebilecek görsel işi yok (metinden görsel ya da k2e)."]
    oranlar = select_ratio(c, request, [(n, x["yap"].get("prompt")) for n, x in isler], cpu)
    edits = [{"job": n, "aspect": oranlar[n]} for n, _ in isler if oranlar.get(n)]
    ready = prepare_suggestion({"do": "queue_edit", "edits": edits})
    if isinstance(ready, str):
        return [f"Oranlar alınamadı: {ready}"]
    return uygula(ready[0])


def prepare_suggestion(e):
    """Oneri karti icin: S numaralarini sira id'sine cevirir. (eylem, ozet, detay) ya da hata metni (str)."""
    no = numaralar()
    duzenler = []
    for d in e.get("edits") or []:
        if not isinstance(d, dict):
            continue
        job = str(d.get("job") or "").strip().upper()
        hedef = [x for x in no.values() if is_image_job(x) and not x.get("tut")] if job in ("ALL", "HEPSI") else [no[job]] if job in no else []
        if not hedef:
            return f"queue_edit: unknown job {d.get('job')!r} (use S1, S2... from the queue list, or all)"
        degisim = {k: d[k] for k in ("aspect", "append", "prompt") if str(d.get(k) or "").strip()}
        ekler = clean_extra_loras(d.get("extra_loras"))  # 2026-12-05: bekleyen ise stil/ifade LoRA'si ekleme
        if ekler:
            mevcut = chat_extra_loras()
            bilinmeyen = [x["name"] for x in ekler if x["name"] not in mevcut]
            if bilinmeyen:
                return f"queue_edit: unknown extra lora {bilinmeyen[0]!r}; use one from the Extra LoRAs list"
            degisim["extra_loras"] = [{"name": x["name"], "dosya": mevcut[x["name"]]["dosya"], "guc": x.get("strength", mevcut[x["name"]]["guc"])} for x in ekler]
        if d.get("remove") is True:
            degisim = {"remove": True}
        if "aspect" in degisim:
            if not ratio_key(degisim["aspect"]):
                return f"queue_edit: unknown aspect {degisim['aspect']!r}"
            degisim["aspect"] = ratio_key(degisim["aspect"])
        if not degisim:
            continue
        duzenler += [dict(degisim, id=x["id"], no=n) for n, x in no.items() if any(x is h for h in hedef)]
    if not duzenler:
        return "queue_edit: no changes"
    def format_change(d):
        if d.get("remove"):
            return f"{d['no']}: sıradan çıkar"
        ne = ([f"oran → {d['aspect']}"] if "aspect" in d else []) + ([f"ekle: {d['append']}"] if "append" in d else []) \
            + (["prompt yeniden yazılır"] if "prompt" in d else []) + [f"LoRA ekle: {x['name']} {x['guc']}" for x in d.get("extra_loras") or []]
        return f"{d['no']}: " + "; ".join(ne)
    return {"do": "queue_edit", "edits": duzenler}, f"Sıra düzenleme · {len({d['id'] for d in duzenler})} iş", "\n".join(map(format_change, duzenler))


def uygula(eylem):
    """Duzenlemeleri siraya yazar; Turkce sonuc satirlarini dondurur."""
    result = []
    for d in eylem.get("edits") or []:
        x = next((y for y in runtime_state.sira if y["id"] == d.get("id")), None)
        if not x or not is_image_job(x):
            result.append(f"{d.get('no')}: başlamış ya da sıradan çıkmış, atlandı")
            continue
        if x.get("tut"):
            result.append(f"{d.get('no')}: Yeni'de düzenleniyor, dokunulmadı")
            continue
        if d.get("remove"):
            runtime_state.sira.remove(x)
            result.append(f"{d['no']}: sıradan çıkarıldı")
            continue
        y, yapilan = x["yap"], []
        if d.get("aspect"):
            if ratio_can_change(y):
                yapilan.append(f"oran aynı kaldı ({d['aspect']})" if y.get("boyut") == d["aspect"]
                               else f"oran {y.get('boyut')} → {d['aspect']}")
                y["boyut"] = d["aspect"]
            else:
                yapilan.append("oran değişmedi (giriş görselinin oranı)")
        prompt = str(y.get("prompt") or "")
        if d.get("prompt"):
            prompt = str(d["prompt"]).strip()
            yapilan.append("prompt yeniden yazıldı")
        if d.get("append"):
            ek = str(d["append"]).strip()
            prompt = prompt.rstrip() + ("\n" if "\n" in prompt else " ") + ek
            yapilan.append(f"eklendi: {ek}")
        for ek in d.get("extra_loras") or []:
            loralar = [tuple(l) for l in y.get("loralar") or []]
            loralar = [l for l in loralar if l[0] != ek["dosya"]] + [(ek["dosya"], ek["guc"])]
            y["loralar"] = loralar
            for detay in (y.get("detay"), x.get("ayar")):
                if isinstance(detay, dict):
                    detay["loralar"] = [{"dosya": a, "ad": a.removesuffix(".safetensors"), "guc": g} for a, g in loralar]
            yapilan.append(f"LoRA eklendi: {ek['name']} {ek['guc']}")
        if prompt != y.get("prompt"):
            y["prompt"] = prompt
            x["prompt"] = prompt
            x["baslik"] = (x["baslik"].split(" · ")[0] + " · " + prompt)[:80]
        for detay in (y.get("detay"), x.get("ayar")):  # galerideki ayrinti ve sira karti
            if isinstance(detay, dict):
                detay.update(en=prompt, tr="")
                if y.get("png") is None:  # metinden gorselde ayrinti orani gosterir (k2e'de oran yalniz yap'ta)
                    detay["boyut"] = y["boyut"]
        x["baslat"] = get_queued_job(y)  # baslatici yap'in kopyasini tutar; yeniden kurulmazsa eski prompt calisir
        result.append(f"{d['no']}: " + ", ".join(yapilan))
    save_queue()
    return result

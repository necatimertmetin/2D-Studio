"""Qwen sohbetinin temeli: akisli cagri (kut_akis) ve JSON semasi, sohbet dosyasi, pencere/ozet, Qwen videolari,
adim ve bekleme bilgisi, islemci/GPU mod secimi. qwen_eylem ve qwen_sohbet bunun ustune kurulu.
studio_server.py bolme 7a (2026-11-25), yalniz tasima. studio_server'i import etmez (studio_server __main__ olarak calisir)."""
from core.compatibility import legacy_parameters
import asyncio
import io
import json
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image, ImageOps

from generation import engine as pipeline_engine
from media import references as reference_library
from core import state as runtime_state
from jobs import queue as job_queue
from twod.prompts import read_prompt
from generation.comfy import is_comfy_job_queued
from core.state import CIKTI, ISLER, IS_ADI, durum, kut_ajan, kut_cpu, write_log, oturum, sira, yan
from llm.api import session_is_queued
from jobs.queue import start_session, enqueue_job


# Sunucu sema/response_format'i reddederse (yalniz HTTP 400 + bu kelimeler) bir kez loglanir, surec boyunca semasiz devam edilir.
KUT_SEMA_HATASI = re.compile(r"schema|response_format|grammar", re.I)
kut_sema_durum = {"destek": None}  # None: denenmedi, True: calisti, False: reddedildi


def stream_chat_reply(c, mesajlar, sicaklik, max_tokens, kesilebilir=False, schema=None):
    """Cevirici.sohbet'in akisli hali: yazilan metin kut_ajan["canli"]'ya parca parca duser, sayfa canli gosterir.
    sema: JSON Schema; llama-server ciktiyi grammar ile bu yapiya kisitlar (2026-11-24). Akis ayni kalir."""
    c._start_server()
    if kut_sema_durum["destek"] is False:
        schema = None

    def open_stream(sema_):
        govde = json.dumps({"messages": mesajlar, "temperature": sicaklik, "max_tokens": max_tokens, "stream": True,
                            "chat_template_kwargs": {"enable_thinking": False},
                            **({"response_format": {"type": "json_schema", "json_schema": {"name": "zincir_ajan", "schema": sema_}}} if sema_ else {})}).encode()
        request_data = urllib.request.Request(f"http://127.0.0.1:{c.port}/v1/chat/completions", data=govde, headers={"Content-Type": "application/json"})
        return urllib.request.urlopen(request_data, timeout=900)

    try:
        yanit_ = open_stream(schema)
    except urllib.error.HTTPError as h:
        if not schema or h.code != 400:
            raise
        ayrinti = h.read().decode("utf-8", "replace")[:500]
        if not KUT_SEMA_HATASI.search(ayrinti):
            raise urllib.error.HTTPError(h.url, h.code, f"{h.reason}: {ayrinti}", h.headers, None) from h
        kut_sema_durum["destek"] = False
        write_log(f"2D JSON şeması reddedildi (HTTP 400), şemasız devam ediliyor: {ayrinti[:300]}")
        yanit_ = open_stream(None)
    else:
        if schema:
            kut_sema_durum["destek"] = True
    text = ""
    kut_ajan["canli"] = ""
    kut_ajan["son_bitis"] = None  # "length": max_tokens'ta kesildi (JSON yarim kalir)
    with yanit_ as r:
        for satir in r:
            satir = satir.decode("utf-8", "replace").strip()
            if not satir.startswith("data:") or satir == "data: [DONE]":
                continue
            try:
                secim_ = json.loads(satir[5:])["choices"][0]
                text += secim_["delta"].get("content") or ""
                if secim_.get("finish_reason"):
                    kut_ajan["son_bitis"] = secim_["finish_reason"]
            except (ValueError, KeyError, IndexError, TypeError):
                continue
            kut_ajan["canli"] = text
            if kut_ajan["iptal"] or (kesilebilir and kut_ajan.get("gpuya_gec")):  # gpuya_gec: adim GPU'da bastan yazilir
                break
    kut_ajan["canli"] = ""
    if kesilebilir and kut_ajan.get("gpuya_gec"):
        return ""
    result = re.sub(r"<think>.*?</think>", "", text, flags=re.S).split("</think>")[-1].strip()
    if not result:
        raise RuntimeError("2D boş cevap verdi.")
    return result


def chat_thumbnail_png(id_, en=448):
    with Image.open(reference_library.reference_path(id_)) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((en, en))
        c = io.BytesIO()
        im.save(c, "JPEG", quality=85)
        return c.getvalue()


def extract_json(response):
    """Cevaptaki ilk gecerli JSON nesnesi. Once ilk '{' ile son '}' arasi denenir; olmazsa (JSON'dan sonra
    aciklama/ikinci nesne, ```json cercevesi) her '{' konumundan raw_decode denenir."""
    response = response or ""
    bulunan = re.search(r"\{.*\}", response, re.S)
    if bulunan:
        try:
            v = json.loads(bulunan[0])
            if isinstance(v, dict):
                return v
        except ValueError:
            pass
    coz = json.JSONDecoder()
    for m in re.finditer(r"\{", response):
        try:
            v, _son = coz.raw_decode(response, m.start())
        except ValueError:
            continue
        if isinstance(v, dict):
            return v
    return None


@legacy_parameters(ad="name", metin="text", ek="extra")
def log_qwen_error(name, text, extra=""):
    """Gecersiz Qwen cevabini user/zincir_qwen_hata/ altina yazar (neden bozuldugu sonradan okunabilsin). Yol ya da None."""
    try:
        folder = pipeline_engine.KOK / "user" / "zincir_qwen_hata"
        folder.mkdir(parents=True, exist_ok=True)
        eskiler = sorted(folder.glob("*.txt"))
        for f in eskiler[:-49]:  # en fazla 50 dosya
            f.unlink(missing_ok=True)
        path = folder / f"{time.strftime('%Y%m%d-%H%M%S')}_{name}.txt"
        path.write_text(f"{extra}\n---\n{text or ''}", encoding="utf-8")
        return path
    except Exception:
        return None


KUT_NIYETLER = ("chat", "compose", "act")
ORAN_QWEN = ["1:1", "4:3", "3:4", "3:2", "2:3", "16:9", "9:16", "21:9", "9:21"]


def ratio_key(x):
    x = str(x or "").strip().lower().replace(" ", "")
    return x if x in pipeline_engine.BOYUTLAR else None


# Ajan cevabinin yapisi (kut_akis sema=). Alan sirasi sabit; thought yok. actions ogeleri serbest nesne (eylem alanlari kisitlanmaz).
KUT_SEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": list(KUT_NIYETLER)},
        "actions": {"type": "array", "items": {"type": "object"}},
        "prompts": {"type": "array", "items": {"type": "object", "properties": {
            "model": {"type": "string"}, "text": {"type": "string"}, "note": {"type": "string"}, "lora": {"type": "string"},
            "aspect": {"type": "string", "enum": ORAN_QWEN},
            "chips": {"type": "array", "items": {"type": "string"}},
            "extra_loras": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "strength": {"type": "number"}},
                                                         "required": ["name"]}}},  # 2026-12-05: stil/ifade/gercekcilik LoRA'lari  # cip modu (qwen_cip): text bos, prompt koddan
            "required": ["model", "text", "aspect"]}},  # oran tamamen Qwen'in (kullanıcı, 2026-11-25); video promptlarinda yok sayilir
        "reply": {"type": "string"},
        "batch": {"type": "integer"},  # 2026-12-08: kullanici 4'ten fazla prompt istiyorsa sayisi (qwen_toplu.batch_sayisi)
    },
    "required": ["intent", "actions", "prompts", "reply"],
    "additionalProperties": False,
}
KUT_DURUM_EN = {"bekliyor": "pending: the user has not decided yet; do not propose it again", "onaylandi": "approved", "vazgecildi": "declined",
                "uygulandi": "applied", "hata": "failed"}


def chat_history_summary(m, tam=False):
    """Gecmisteki asistan mesaji Qwen'e ham JSON yerine duz metin olarak gider (ham JSON'u gorunce yeni cevapta eylemi tekrarliyordu).
    Niyet, cevap ve oneriler durumlariyla yazilir. tam: en son prompt/oneri iceren mesaj; promptlarin ve oneri detayinin tam metni gider
    ("bunu iyilestir", "tamam bunu ciz" icin). Daha eskilerde metinler atilir (Qwen eski senaryoyu kopyaliyordu)."""
    v = extract_json(m.get("en") or "") if str(m.get("en") or "").lstrip().startswith("{") else None
    response = str((v or {}).get("reply") or m.get("en") or m.get("metin") or "").strip()
    niyet = m.get("intent") or (v or {}).get("intent")
    satirlar = [(f"[{niyet}] " if niyet in KUT_NIYETLER else "") + response]
    promptlar = [p for p in m.get("prompts") or [] if isinstance(p, dict) and p.get("text")]
    if promptlar:
        if tam and len(promptlar) > 8:  # toplu yazim (qwen_toplu): 20 tam metin baglami doldurur, numarali kisa ozet gider
            satirlar.append(f"Prompts in this answer ({len(promptlar)}, shortened):")
            satirlar += [f"{i}. {' '.join(str(p['text']).split()[:24])} ..." for i, p in enumerate(promptlar, 1)]
        elif tam:
            satirlar.append("Prompts in this answer (latest, full text):")
            satirlar += [f"- {p.get('model') or '?'}{' (' + p['note'] + ')' if p.get('note') else ''}: {p['text']}" for p in promptlar]
        else:
            satirlar.append(f"({len(promptlar)} older prompt(s) omitted)")
    fikirler = [f.get("en") for f in m.get("fikirler") or [] if f.get("en")]  # fikir modu listesi (qwen_fikir); kisa, hep gider
    if fikirler:
        satirlar.append("Idea list in this answer: " + " ".join(f"{i}) {f}" for i, f in enumerate(fikirler, 1)))
    for o in m.get("oneriler") or []:
        satir = f"Proposal: {o.get('ozet') or o.get('eylem', {}).get('do', '?')} — {KUT_DURUM_EN.get(o.get('durum'), o.get('durum') or '?')}"
        if tam and o.get("detay"):
            satir += f"\n  Full text: {o['detay']}"
        satirlar.append(satir)
    return "\n".join(s for s in satirlar if s)


@legacy_parameters(metin="text")
def append_chat_step(text, idler, gecici=False):
    a = kut_ajan["adimlar"]
    if a and a[-1].get("gecici"):  # "Bakiyor 4/40" gibi ilerleme satiri bir sonrakiyle yer degistirir
        a.pop()
    a.append({"metin": text, "idler": idler[:8], "gecici": gecici})


async def chat_wait_reason():
    """Siradaki Qwen oturumunun neden baslamadigi, sayfada gorunsun diye."""
    onunde = [x["baslik"] for x in sira if x["tur"] != "qwen"][:2]
    if runtime_state.calisan and runtime_state.calisan["tur"] != "qwen":
        return f"şu an çalışan iş bitince açılır ({runtime_state.calisan['baslik']})"
    if kut_cpu["aktif"]:
        return "işlemcideki 2D işi bitince açılır"
    if durum["calisiyor"] or yan["calisiyor"]:
        return "çalışan iş bitince açılır"
    if await asyncio.to_thread(is_comfy_job_queued):
        return "ComfyUI'nin kendi kuyruğundaki iş bitince açılır"
    if onunde:
        return "önündeki işler bitince açılır: " + ", ".join(onunde)
    return "birazdan açılır"


KUT_SIRADA_SOZ = [
    "Bekle aşkım, geliyorum hemen 💕",
    "Elimdeki işi bitiriyorum, sonra tamamen seninim 😘",
    "Az kaldı canım, bir dakika sabret 🥰",
    "Geliyorum bebeğim, sakın bir yere gitme 💋",
    "Hazırlanıyorum aşkım, birazdan yanındayım ✨",
]
KUT_ACILIS_SOZ = [
    "Geldim geldim, saçlarımı topluyorum 😊",
    "Uyanıyorum aşkım, bir saniye… ☺️",
    "Neredeyse oradayım bebeğim 💕",
]


async def wait_for_chat_session():
    """GPU oturumu kapaliysa siraya koyar ve acilmasini bekler."""
    if oturum["durum"] is None:
        if not session_is_queued():  # sirada baska bir Qwen oturumu varsa o acar; sohbet ayni oturumu kullanir
            enqueue_job("qwen", "2D sohbeti (GPU, ComfyUI kapanır)", start_session)
        oturum.update(durum="sirada", hata=None)
    import random
    sirada_soz = random.choice(KUT_SIRADA_SOZ)  # bekleme boyunca ayni soz kalsin, her 2 sn'de degisip titremesin
    acilis_soz = random.choice(KUT_ACILIS_SOZ)
    while oturum["durum"] != "acik":
        if kut_ajan["iptal"]:
            raise RuntimeError("Durduruldu.")
        if oturum["durum"] is None:
            raise RuntimeError(oturum.get("hata") or "2D oturumu açılamadı.")
        kut_ajan["bekliyor"] = sirada_soz if oturum["durum"] == "sirada" else acilis_soz
        await asyncio.sleep(2)
    kut_ajan["bekliyor"] = None
    oturum["son"] = time.time()


async def select_chat_mode(agir=False):
    """Kullanıcının kurali (2026-11-14): GPU bossa GPU (oturum hemen acilir, ComfyUI kapanir). GPU'da is varsa islemcide baslar
    (RAM yetiyorsa; ComfyUI isi surer, sira durmaz), GPU sirasi bitince GPU'ya gecer. agir=True (cok gorsel): islemciye gitmez, GPU'yu bekler.
    Islemcide sabitse (kut_cpu_sabit) her zaman islemci."""
    # 2026-12-08 kullanıcı: islemci secenegi komple kaldirildi; her zaman GPU oturumu (gerekirse sirada bekler)
    if oturum["durum"] == "acik" and runtime_state.cevirici and runtime_state.cevirici.gpu:
        oturum["son"] = time.time()
        return "gpu"
    await wait_for_chat_session()
    return "gpu"


@legacy_parameters(adet="count")
def chat_videos(count=8):
    """Qwen'in ses ekleyebilecegi son videolar: zincir isleri (parcali) ve Qwen'in ekledigi islerin cikti videolari. V1 en yeni."""
    sonuc = []
    for k in sorted((p for p in ISLER.iterdir() if p.is_dir() and IS_ADI.fullmatch(p.name)), key=lambda p: p.name, reverse=True)[:count]:
        if not (k / f"{k.name}.mp4").exists():
            continue
        try:
            setting = json.loads((k / "is.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        sonuc.append({"tur": "zincir", "ad": k.name, "parca": len(setting["parcalar"]), "sn": sum(setting["sureler"]), "zaman": (k / f"{k.name}.mp4").stat().st_mtime,
                      "baslik": (setting["parcalar"][0].get("en") or "")[:90], "ses": any(k.glob(f"{k.name}_ses*.mp4"))})
    for r in reversed(pipeline_engine.read_json(KUT_VIDEOLAR).get("videolar", [])):
        c = Path(r.get("yol") or "")
        if c.suffix.lower() in (".mp4", ".webm") and c.is_relative_to(CIKTI) and c.exists() and not any(v.get("yol") == str(c) for v in sonuc):
            sonuc.append({"tur": "cikti", "yol": str(c), "parca": 1, "zaman": c.stat().st_mtime, "baslik": r.get("baslik", "")[:90], "ses": "_ses" in c.stem})
    sonuc.sort(key=lambda v: -v["zaman"])
    for i, v in enumerate(sonuc[:count], 1):
        v["no"] = f"V{i}"
    return sonuc[:count]


def chat_video_line(v):
    return (f"{v['no']} | {'chain video, ' + str(v['parca']) + ' clips' if v['tur'] == 'zincir' else 'video'} | "
            f"{time.strftime('%m-%d %H:%M', time.localtime(v['zaman']))} | {'has sound' if v['ses'] else 'no sound'} | {v['baslik']}")


# Qwen sohbetinin gecmisi sunucuda: telefon ve PC ayni sohbeti gorur. surum her degisiklikte artar, sayfa degisince gecmisi yeniden ceker.
KUT_SOHBET = pipeline_engine.KOK / "user" / "zincir_kut_sohbet.json"
KUT_VIDEOLAR = pipeline_engine.KOK / "user" / "zincir_kut_videolar.json"  # Qwen'in ekledigi islerin video ciktilari (zincir disi), ses eklemek icin
kut_video_kilit = threading.Lock()
kut_sohbet_kilit = threading.Lock()


def read_chat():
    v = pipeline_engine.read_json(KUT_SOHBET)
    return {"surum": v.get("surum", 0), "donem": v.get("donem", 0), "mesajlar": v.get("mesajlar", []), "ozet": v.get("ozet", [])}


# Sohbet ozeti (kullanıcı, 2026-11-25): Qwen'e son KUT_PENCERE mesaj gider; pencereden tasan mesajlar KUT_OZET_ESIK kadar birikince
# Qwen ayni oturumda kisaca ozetler. Ozet "ozet" alaninda (Turkce satirlar), her istekte sistem metninin basina eklenir. Kesin is
# ayarlari (mod, LoRA, oran) ozete yazilmaz: kut_son_is'ten gelir. Temizle ozeti de siler; sayfada "📝 Özet" ile gorulur/duzenlenir.
KUT_PENCERE = 12
KUT_OZET_ESIK = 6  # o zamana kadar tasanlar pencerede kalir: hicbir mesaj ne pencerede ne ozette olmadan kaybolmaz


def chat_message_key(m):
    """Ozetlenen mesaji dosyada isaretlemek icin (mesajlarin kimligi yok; liste arada kayabilir)."""
    return (m.get("rol"), str(m.get("metin", ""))[:500])


def chat_history_entry(m):
    """Sohbet dosyasindaki mesajin ajana giden hali: oneri durumlari, niyet ve promptlar da gider (kut_gecmis_ozet)."""
    return {"rol": m["rol"], "metin": m["metin"], "en": m.get("en"), "intent": m.get("intent"), "prompts": m.get("prompts") or [],
            "fikirler": m.get("fikirler") or [],
            "oneriler": [{"ozet": o.get("ozet"), "durum": o.get("durum"), "detay": o.get("detay"), "eylem": {"do": (o.get("eylem") or {}).get("do")}}
                         for o in m.get("oneriler") or []]}


def select_chat_window(mesajlar):
    """(pencere, ozetlenecek, tum tasanlarin anahtarlari). Tasan ama ozetlenmemis mesajlar esige kadar pencereye eklenir."""
    uygun = [m for m in mesajlar if not m.get("hata") and str(m.get("metin", "")).strip()]
    last = uygun[-KUT_PENCERE:]
    tasan = [m for m in uygun[:-KUT_PENCERE] if not m.get("ozetlendi")]
    if len(tasan) < KUT_OZET_ESIK:
        return tasan + last, [], []
    return last, tasan[-30:], [chat_message_key(m) for m in tasan]  # ilk seferde cok birikmisse en yeni 30'u ozetlenir


_TR_ASCII = str.maketrans("çğıöşüâîû", "cgiosuaiu")
_DOLGU = {"hadi", "haydi", "hade"}  # tekrar karsilastirmasinda sayilmaz: "hadi çiz" = "çiz"


def chat_unique_key(metin):
    """Tekrar karsilastirmasi icin: Turkce harf farki (ç/c, ı/i, ş/s...), buyuk-kucuk harf, noktalama ve bosluk sayilmaz.
    "hepsini çiz" = "hepsini ciz" = "HEPSİNİ ÇİZ" = "hepsını cız" (kullanıcı, 2026-11-25). "hadi/haydi" dolgu sayilir: "hadi çiz" = "çiz"."""
    metin = str(metin).replace("İ", "i").replace("I", "ı").lower().translate(_TR_ASCII)
    metin = re.sub(r"[\W_]+", " ", metin).strip()
    kelimeler = [k for k in metin.split() if k not in _DOLGU]
    return " ".join(kelimeler) or metin  # yalniz "hadi" yazildiysa o kalir


def deduplicate_chat_summary(lines):
    """Ozet satirlarini temizler; buyuk-kucuk harf, noktalama ve bosluk farki disinda ayni olan satiri bir kez tutar (sira korunur).
    Qwen ayni satirlari dongude tekrar yaziyordu (2026-11-25, kullanıcı: 19 satirin 12'si tekrardi)."""
    gorulen, tekil = set(), []
    for s in lines:
        s = str(s).strip().lstrip("-• ").strip()[:300]
        key = chat_unique_key(s)
        if key and key not in gorulen:
            gorulen.add(key)
            tekil.append(s)
    return tekil[:20]


def summarize_chat(c, ozet, messages, cpu=False):
    """Mevcut ozet + pencereden tasan mesajlar -> yeni ozet satirlari; gecersiz cevapta None (ozet degismez).
    Ayni mesaj ("hepsini çiz" / "hepsini ciz", "...sıraya koydum") birden cok kez tastiysa Qwen'e bir kez gider."""
    lines, gorulen = [], set()
    for m in messages:
        text = m["metin"] if m["rol"] == "user" else chat_history_summary(m)
        satir = ("User: " if m["rol"] == "user" else "Assistant: ") + re.sub(r"\s+", " ", str(text)).strip()[:600 if cpu else 1200]
        if chat_unique_key(satir) not in gorulen:
            gorulen.add(chat_unique_key(satir))
            lines.append(satir)
    kullanici = ("Current summary:\n" + ("\n".join(f"- {s}" for s in ozet) if ozet else "(empty)")
                 + "\n\nOlder messages that left the window (oldest first):\n" + "\n".join(lines))
    response = c.chat([{"role": "system", "content": read_prompt("summary")}, {"role": "user", "content": kullanici}],
                     0.1, 900, ek={"response_format": {"type": "json_object"}})
    v = extract_json(response) or {}
    if not isinstance(v.get("lines"), list):
        return None
    return deduplicate_chat_summary(v["lines"])


def save_chat_summary(summary, anahtarlar=(), period=None):
    """Ozeti yazar, anahtarlari verilen mesajlari "ozetlendi" isaretler. Arada Temizle'ye basildiysa yazmaz (None)."""
    anahtarlar = set(anahtarlar)
    with kut_sohbet_kilit:
        v = read_chat()
        if period is not None and v["donem"] != period:
            return None
        for m in v["mesajlar"]:
            if chat_message_key(m) in anahtarlar:
                m["ozetlendi"] = True
        v["ozet"] = deduplicate_chat_summary(summary)
        v["surum"] += 1
        pipeline_engine.write_json(KUT_SOHBET, v)
        return v


def switch_chat(f, period=None):
    """f(mesajlar) listeyi yerinde degistirir; son 60 mesaj tutulur.
    donem: yazan is hangi sohbet donemine ait; arada Temizle'ye basildiysa (donem degisti) hicbir sey yazilmaz, None doner."""
    with kut_sohbet_kilit:
        v = read_chat()
        if period is not None and v["donem"] != period:
            return None
        f(v["mesajlar"])
        v["mesajlar"] = v["mesajlar"][-60:]
        v["surum"] += 1
        pipeline_engine.write_json(KUT_SOHBET, v)
        return v


def notify_job_finished(x):
    """sira_yurut cagirir: Qwen'in ekledigi is bitti. Cikti videosuysa (zincir isleri zaten ISLER'de) Qwen'in ses ekleyebilecegi
    videolar listesine yazilir (kut_videolar). 2026-11-25: cikti kontrolu (Qwen'in sonuca bakip yorum yazmasi) kaldirildi."""
    if x["tur"] == "zincir" or not yan.get("sonuc"):
        return
    c = CIKTI / yan["sonuc"]
    if c.suffix.lower() not in (".mp4", ".webm"):
        return
    with kut_video_kilit:
        v = pipeline_engine.read_json(KUT_VIDEOLAR)
        items = [k for k in v.get("videolar", []) if k.get("yol") != str(c)] + [{"yol": str(c), "baslik": x["baslik"]}]
        pipeline_engine.write_json(KUT_VIDEOLAR, {"videolar": items[-30:]})


job_queue.notify_job_finished = notify_job_finished  # sira_yurut Qwen isi bitince cagirir (bolme 4. adim)

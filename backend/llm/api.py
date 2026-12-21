"""Zincir Web'in Qwen/ceviri uclari: Qwen kullanilabilir mi (oturum, RAM), prompt cevirisi, Google ceviri, Qwen GPU oturumu,
Fotograftan karakter promptu/uretimi ve Qwen ile senaryo bolme.
studio_server.py bolme 6b (2026-11-25), yalniz tasima. studio_server'i import etmez (studio_server __main__ olarak calisir)."""
from core.compatibility import legacy_parameters
import asyncio
import base64
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import psutil
from aiohttp import web

from generation import engine as pipeline_engine
from llm import photo_prompts as reference_prompts
from core import state as runtime_state
from twod.prompts import read_prompt
from generation.comfy import restart_comfy_process
from lora.catalog import list_image_loras, chat_character_loras
from core.state import error_response, kut_ajan, kut_cpu_sabit, write_log, oturum, sira
from jobs.queue import (
    with_translator, photo_size, is_gpu_photo_job, photo_cover, photo_krea_jobs, photo_prompts, start_session, queue_image, queue_cover,
    enqueue_job,
)

_CEVIRICI_YOL = str(pipeline_engine.PROJE / "comfy_nodes" / "prompt_translation")
if _CEVIRICI_YOL not in sys.path:  # studio_server de ekliyor; tek basina import edilince de calissin
    sys.path.insert(0, _CEVIRICI_YOL)
from translator import ACIK_EK, FOTO_LLM_MODELLER, LLM_MODELLER, MMPROJ, REVIZE_SISTEM, SABIT_SISTEM, SISTEM, select_model, get_selected_model  # noqa: E402


async def handle_model_selection(request):
    """GET/POST {model}: Qwen sohbetinin GPU'da hangi LLM ile acilacagi (2026-12-08). Acik model degismez; kapatip acinca gecer."""
    if request.method == "POST":
        g = await request.json()
        if isinstance(g.get("toplu_json"), bool):  # 2D metinden gorselleri toplu JSON ile yazsin mi (qwen_toplu_json)
            from llm import batch_prompts as qwen_toplu_json
            qwen_toplu_json.configure(g["toplu_json"])
        if g.get("model") is not None:
            try:
                select_model(g.get("model"))
            except ValueError as e:
                return error_response(str(e))
    acik = runtime_state.cevirici.llm if runtime_state.cevirici and runtime_state.cevirici.surec else None
    from llm import batch_prompts as qwen_toplu_json
    foto_secenekler = [{"id": k, "ad": v[0], "var": v[1].exists(), "gorur": v[2].exists()} for k, v in FOTO_LLM_MODELLER.items()]
    return web.json_response({"model": get_selected_model(), "acik": acik, "toplu_json": qwen_toplu_json.is_enabled(),
                              "secenekler": [s for s in foto_secenekler if s["id"] in LLM_MODELLER],
                              "foto_secenekler": foto_secenekler})


def close_orphaned_qwen():
    """Zincir Web zorla kapatilinca Qwen sureci acik kalip ~5.3 GB tutuyor, Krea isinde bekci ComfyUI'i kesiyordu (2026-11-05)."""
    for s_ in psutil.process_iter(["name"]):
        try:
            if "llama-server" in (s_.info["name"] or "") and s_.parent() is None:
                write_log(f"Sahipsiz Qwen süreci kapatıldı (pid {s_.pid}).")
                s_.kill()
        except psutil.Error:
            pass


def request_image(g):
    """Sayfa, secilen baslangic gorselini kucultup base64 olarak yollar; model sahneyi gorsun diye."""
    return base64.b64decode(g["gorsel"]) if g.get("gorsel") else None


MESGUL = "ComfyUI'da iş sürüyor; çevirici iş bitince kullanılabilir."


async def qwen_unavailable():
    """Qwen ya GPU oturumunda ya da ComfyUI bosken islemcide calisir; ikisi de degilse hata mesaji."""
    # 2026-12-08: hata verme, siraya girsin; cevirici_kullan GPU oturumunu siraya koyup acilmasini bekler
    if oturum["durum"] == "acik":
        oturum["son"] = time.time()
    return None


async def translate_prompt_request(req):
    if m := await qwen_unavailable():
        return error_response(m, 409)
    g = await req.json()
    # Kontrol ekranindaki "Turkce soyle, yeniden yazsin" (yaz.js revize): parca (SISTEM/REVIZE) ya da sabit tarif. Gorsel modundaki
    # "Prompt yaz" (t2i/duzenle/tarif) 2026-11-25'te kalkti.
    system_text = {"sabit": SABIT_SISTEM, "revize": REVIZE_SISTEM}.get(g.get("tur"), SISTEM)
    metin, gorsel = g["metin"], request_image(g)
    if system_text is SABIT_SISTEM and not metin.strip():
        if gorsel is None or not MMPROJ.exists():
            return error_response("Görselden tarif için başlangıç görseli ve 2D görsel modeli (mmproj) gerekli.")
        metin = "No note given. Describe the start image."
    else:  # 9B Ingilizcede daha iyi: Google cevirisi de eklenir; Turkce asli kalir cunku Google he/she'yi karistiriyor
        on, request_data = metin.split("\n\nRequested change:\n", 1) if system_text is REVIZE_SISTEM and "\n\nRequested change:\n" in metin else ("", metin)
        try:
            english_request = await asyncio.to_thread(google_translate, request_data) if request_data.strip() else ""
        except (OSError, ValueError, IndexError):
            english_request = ""  # Google calismazsa sadece Turkcesi gider
        if english_request and english_request.strip() != request_data.strip():
            request_data = f"{request_data}\n(English machine translation, use the original above for who does what: {english_request})"
        metin = f"{on}\n\nRequested change:\n{request_data}" if on else request_data
    yazim = system_text
    if system_text in (SISTEM, REVIZE_SISTEM):
        engel, acik = check_content_rules(g, g["metin"], metin)
        if engel:
            return error_response(engel, 403)
        yazim = system_text +  acik
    try:
        en = await asyncio.to_thread(with_translator, lambda c: c.translate(metin, bool(g.get("yenile")), gorsel, yazim))
    except (RuntimeError, OSError) as e:
        return error_response(str(e), 500)
    return web.json_response({"en": clean_tags(en)})


def google_translate(metin, hedef="en"):
    """Google Translate (anahtarsiz web ucu). Cumle cumle cevrilir: Google dili tum yaziya bakip tek
    dil sectigi icin karisik yazida Turkce cumleler atlaniyordu; zaten hedef dildeki cumleler aynen kalir."""
    if hedef == "tr":  # Google "cock"u horoz, "pussy"yi kedi yapiyor; sadece ekranda gorunen Turkce icin kelime degistirilir
        for previous, yeni in (("cocks", "penises"), ("cock", "penis"), ("dick", "penis"), ("pussy", "vagina")):
            metin = re.sub(rf"\b{previous}\b", yeni, metin, flags=re.I)
    return "\n".join(" ".join(google_translate_sentence(c, hedef) for c in re.split(r"(?<=[.!?;])\s*", satir) if c.strip())
                     for satir in metin.strip().split("\n"))


@legacy_parameters(hedef="target")
def google_translate_sentence(cumle, target="en"):
    url = "https://translate.googleapis.com/translate_a/single?" + urllib.parse.urlencode({"client": "gtx", "sl": "auto", "tl": target, "dt": "t", "q": cumle})
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
        cevap = json.loads(r.read())
    return cumle.strip() if cevap[2] == target else "".join(p[0] for p in cevap[0] if p[0]).strip()


async def translate_images_request(req):
    g = await req.json()
    metinler, hedef = g["metinler"], g.get("hedef", "en")
    try:
        en = await asyncio.gather(*(asyncio.to_thread(google_translate, m, hedef) if m.strip() else asyncio.sleep(0, "") for m in metinler))
    except urllib.error.HTTPError as e:
        if e.code != 429:
            return error_response(f"Google Translate çalışmadı: {e}", 502)
        # Google kota doldu (429 Too Many Requests): cevirmeden devam et, metin oldugu gibi prompt olur
        return web.json_response({"en": metinler, "uyari": "Google Translate kotası doldu (429), metin çevrilmeden başlatıldı."})
    except (OSError, ValueError, IndexError) as e:
        return error_response(f"Google Translate çalışmadı: {e}", 502)
    return web.json_response({"en": en})


def session_is_queued():
    return next((x for x in sira if x["tur"] == "qwen"), None)


def has_cpu_qwen():
    """Islemcide Qwen sureci var mi (acilmakta olan dahil): sohbet, foto isi ya da sabit mod acmis olabilir."""
    c = runtime_state.cevirici
    return bool(c and not c.gpu and c.surec)


async def handle_model_session(req):
    """islem "ac": Qwen oturumu siraya girer; "bitir": siradaysa cikar, aciksa kapanir (ComfyUI geri acilir)."""
    operation = (await req.json()).get("islem")
    if operation == "cpu_ac":  # 2026-12-08: islemci secenegi kaldirildi
        return error_response("İşlemci seçeneği kaldırıldı; 2D yalnız GPU'da açılır.", 410)
    if operation == "bitir" and not oturum["durum"] and (kut_cpu_sabit["acik"] or has_cpu_qwen()):
        # Eskiden cevirici_kapat kilidi beklerdi: acilis (en cok 3 dk) ya da takilan acilis bitmeden kapanmiyordu (2026-11-25).
        # Sureci dogrudan oldurmek acilis dongusunu de bitirir (Cevirici._ac); calisan sohbet "Durduruldu" ile biter.
        kut_cpu_sabit["acik"] = False
        if kut_ajan.get("durum") == "calisiyor":
            kut_ajan["iptal"] = True
        c = runtime_state.cevirici
        if c and not c.gpu:
            threading.Thread(target=c.close, daemon=True).start()
        write_log("Qwen işlemcide kapatıldı.")
        return web.json_response({"durum": None, "cpu_sabit": False})
    if operation == "ac":
        if not oturum["durum"]:
            enqueue_job("qwen", "2D sohbeti (GPU, ComfyUI kapanır)", start_session)
            oturum.update(durum="sirada", hata=None)
    elif operation == "bitir":
        if x := session_is_queued():
            sira.remove(x)
            oturum["durum"] = None
        elif oturum["durum"] in ("aciliyor", "acik"):
            oturum["bitir"] = True
    else:
        return error_response("Bilinmeyen işlem.")
    return web.json_response({"durum": oturum["durum"]})


@legacy_parameters(metin="text")
def clean_tags(text):
    """Sohbet bicimindeki "All clips:" ve "Clip N:" etiketleri Wan promptuna kadar sizmasin."""
    return re.sub(r"(?im)^\s*(all clips|clip \d+)\s*:\s*", "", text).strip()


def check_content_rules(g, *metinler):

    return None, ACIK_EK


def resolve_photo_lora(g):
    """Fotograftan isteginin LoRA'lari (thread'de): {"lora": kisi adi | "yok", "ek_loralar": [{dosya, guc}]}.
    (lora, hata metni). lora: {"dosya": kisi dosyasi | None, "guc", "tetik": "" (LoRA'siz) | tetik, "ek": [[dosya, guc]]}.
    LoRA'siz ve ek LoRA'lar 2026-12-10: kisi LoRA'si zorunlu degil, realizm vb. LoRA'lar eklenebilir."""
    name = g.get("lora") or "yok"
    if name == "yok":
        kisi = {"dosya": None, "guc": 0, "tetik": ""}
    else:
        kisi = chat_character_loras().get(name)
        if not kisi:
            return None, f"{name} LoRA'sı ya da tetik kelimesi bulunamadı; Ek LoRA'lar listesinden tetiği kaydet."
    gecerli = {l["dosya"] for l in list_image_loras()}
    extra = []
    for x in (g.get("ek_loralar") or [])[:6]:
        if isinstance(x, dict) and x.get("dosya") in gecerli and x["dosya"] != kisi["dosya"]:
            try:
                extra.append([x["dosya"], min(3.0, max(-3.0, float(x.get("guc", 0.8))))])
            except (TypeError, ValueError):
                continue
    return {**kisi, "ad": name, "ek": extra}, None


async def photo_qwen_block():
    """Fotograftan prompt, islemci foto sirasiyla ayni kural: bos RAM yeterse (ya da cevirici zaten aciksa) ComfyUI calisirken
    de islemcide yazar. Yoksa eski yol: ComfyUI bosken, gerekirse bosta duran ComfyUI yeniden baslatilarak. Engel mesaji ya da None."""
    return await qwen_unavailable()  # 2026-12-08: islemci yolu yok; cevirici_kullan GPU oturumunu acar


def photo_llm_model(g):
    model_id = g.get("foto_llm")
    if model_id in (None, ""):
        return None
    if not isinstance(model_id, str) or model_id not in FOTO_LLM_MODELLER:
        raise ValueError("Bilinmeyen referans modeli.")
    name, model, mmproj = FOTO_LLM_MODELLER[model_id][:3]
    if not model.exists() or not mmproj.exists():
        raise ValueError(f"{name} için model veya görsel projektör eksik.")
    return model_id


async def create_reference_prompt(req):
    """{"gorsel": base64 (sayfa kucultur), "not": Turkce istege bagli, "lora": ad}: Qwen fotograftan cerceve/poz/kiyafet/ortam/isik alip
    kisi LoRA'li Krea promptu yazar; yuz LoRA'dan gelir. Cevap {"en", "lora": {dosya, ad, guc, tetik}}; sayfa Krea T2I'a bu LoRA ile yollar."""
    if m := await photo_qwen_block():
        return error_response(m, 409)
    g = await req.json()
    try:
        model_id = photo_llm_model(g)
    except ValueError as e:
        return error_response(str(e), 422)
    gorsel = request_image(g)
    # Birlestir: {"gorseller": [{"gorsel": b64, "rol": poz|kiyafet|sac|mekan|isik|genel}]}, en cok 4 (Qwen baglami)
    try:
        karisim = [(base64.b64decode(x["gorsel"]), x.get("rol") or "genel") for x in (g.get("gorseller") or [])[:4]]
    except (KeyError, TypeError, ValueError):
        return error_response("Fotoğraf listesi geçersiz.")
    if len(karisim) == 1:
        gorsel, karisim = karisim[0][0], []
    if gorsel is None and not karisim:
        return error_response("Önce bir fotoğraf yükle.")
    if not model_id and not MMPROJ.exists():
        return error_response("2D görsel modeli (mmproj) yok; fotoğrafa bakamıyor.", 500)
    kisi, m = await asyncio.to_thread(resolve_photo_lora, g)
    if m:
        return error_response(m)
    not_tr = (g.get("not") or "").strip()
    try:
        not_en = await asyncio.to_thread(google_translate, not_tr) if not_tr else ""
    except (OSError, ValueError, IndexError):
        not_en = not_tr  # Google calismazsa Turkcesi gider; Qwen anlar
    sac = reference_prompts.hair_mode(g.get("sac"))  # stil | lora | foto (2026-12-03)
    zeka = reference_prompts.reasoning_mode(g.get("zeka"))  # zeki (uzun, iki asama) | tembel (eski kisa) (2026-12-08)
    try:
        en = await asyncio.to_thread(with_translator, lambda c: reference_prompts.write_composite_prompt(c, karisim, kisi["tetik"], not_en, not_tr, sac, zeka) if karisim
                                     else reference_prompts.write_photo_prompt(c, gorsel, kisi["tetik"], not_en, not_tr, sac, zeka), model_id=model_id)
    except ValueError as e:
        return error_response(str(e), 422)
    except (RuntimeError, OSError) as e:
        return error_response(str(e), 500)
    en = reference_prompts.add_appearance_details(en, kisi["tetik"], str(g.get("fizik") or "")[:800])
    return web.json_response({"en": en, "tr": not_tr, "lora": {"dosya": kisi["dosya"], "ad": kisi["ad"], "guc": kisi["guc"], "tetik": kisi["tetik"]}})


async def generate_from_reference(req):
    """"Direkt uret": {"gorseller": [{"gorsel": b64, "rol"}], "mod": ayri|birlestir, "not", "adet", "boyut"}. Beklemeden siraya girer;
    sirasi gelince Qwen promptlari yazar, Krea + kisi LoRA cizimleri kendiliginden siraya eklenir. GPU oturumu aciksa hemen yazar."""
    g = await req.json()
    try:
        model_id = photo_llm_model(g)
    except ValueError as e:
        return error_response(str(e), 422)
    mod = "birlestir" if g.get("mod") == "birlestir" else "ayri"
    try:
        liste = [(base64.b64decode(x["gorsel"]), x.get("rol") or "genel") for x in (g.get("gorseller") or [])][:4 if mod == "birlestir" else None]  # ayri: sinir yok
        adet = min(4, max(1, int(g.get("adet", 1))))
    except (KeyError, TypeError, ValueError):
        return error_response("Fotoğraf listesi geçersiz.")
    boyut = g.get("boyut") if g.get("boyut") in pipeline_engine.BOYUTLAR else "9:16"
    # ayri modda her foto kendi oraniyla cizilir (sayfa fotografa en yakin hazir orani yollar); birlestirde tek oran (boyut)
    boyutlar = None if mod == "birlestir" and len(liste) > 1 else \
        [x.get("boyut") if isinstance(x, dict) and x.get("boyut") in pipeline_engine.BOYUTLAR else boyut for x in (g.get("gorseller") or [])][:len(liste)]
    if not liste:
        return error_response("Önce bir fotoğraf yükle.")
    if not model_id and not MMPROJ.exists():
        return error_response("2D görsel modeli (mmproj) yok; fotoğrafa bakamıyor.", 500)
    kisi, m = await asyncio.to_thread(resolve_photo_lora, g)
    if m:
        return error_response(m)
    not_tr = (g.get("not") or "").strip()
    try:
        not_en = await asyncio.to_thread(google_translate, not_tr) if not_tr else ""
    except (OSError, ValueError, IndexError):
        not_en = not_tr
    lora = {"dosya": kisi["dosya"], "guc": kisi["guc"], "tetik": kisi["tetik"], "fizik": str(g.get("fizik") or "")[:800], "ek": kisi["ek"]}
    try:
        mp = float(g.get("mp") or 0)
    except (TypeError, ValueError):
        mp = 0
    if 0.25 <= mp <= 16 and mp != 2:
        lora["mp"] = mp
    sac = reference_prompts.hair_mode(g.get("sac"))
    zeka = reference_prompts.reasoning_mode(g.get("zeka"))
    if oturum["durum"] == "acik":  # Qwen zaten GPU'da: sira beklemez (oturum acikken sira durur)
        oturum["son"] = time.time()

        async def hemen():
            try:
                yazilan = []
                promptlar, hatalar = await asyncio.to_thread(photo_prompts, liste, mod, kisi["tetik"], not_en, not_tr,
                                                             None, lambda p, i: yazilan.append((p, i)), sac=sac, zeka=zeka, model_id=model_id)
                for p, i in yazilan:
                    photo_krea_jobs([p], lora, photo_size(boyut, boyutlar, i), adet, not_tr, photo_cover(liste, mod, i))
                write_log(f"Fotoğraftan sahne (GPU oturumu): {len(promptlar)} prompt, {len(promptlar) * adet} Krea işi sıraya eklendi."
                      + (f" Hata: {'; '.join(hatalar)}" if hatalar else ""))
            except (RuntimeError, OSError, ValueError) as e:
                write_log(f"HATA: Fotoğraftan sahne: {e}")
        asyncio.create_task(hemen())
        return web.json_response({"ok": True, "hemen": True, "gpu": True})
    gpu = is_gpu_photo_job(mod, len(liste))
    n = 1 if mod == "birlestir" and len(liste) > 1 else len(liste)
    yap = {"ad": "foto_uret", "gorseller": [[queue_image(b, f"_foto{i}"), rol] for i, (b, rol) in enumerate(liste)], "mod": mod,
           "tetik": kisi["tetik"], "lora": lora, "boyut": boyut, "boyutlar": boyutlar, "adet": adet, "not_en": not_en, "not_tr": not_tr, "sac": sac, "zeka": zeka, "model_id": model_id}
    title = f"Fotoğraftan sahne · {len(liste)} foto {'birleştir' if mod == 'birlestir' and len(liste) > 1 else 'ayrı'} → {n * adet} görsel ({'GPU' if gpu else 'işlemci'})"
    no = enqueue_job("foto", title, yap, not_tr or title, queue_cover(liste[0][0]))
    return web.json_response({"ok": True, "id": no, "gpu": gpu, "gorsel": n * adet})


async def split_story_request(req):
    """Senaryoyu parca sayisi kadar Ingilizce prompta boler, sabit tarifi de yazar. Parca notlari "Clip N:" olarak gider."""
    if m := await qwen_unavailable():
        return error_response(m, 409)
    g = await req.json()
    hikaye, notlar = g["hikaye"].strip(), g.get("notlar", [])
    if not hikaye and not any(n.strip() for n in notlar):
        return error_response("Önce ne olacağını yaz.")
    # Qwen Turkce hikayeyi bazen cevirmeden kopyaliyor ve sahneleri yumusatiyor; Google'la Ingilizce gidince bolme cok daha iyi
    try:
        hikaye, *notlar = await asyncio.gather(*(asyncio.to_thread(google_translate, m) if m.strip() else asyncio.sleep(0, "") for m in [hikaye, *notlar]))
    except (OSError, ValueError, IndexError) as e:
        return error_response(f"Google Translate çalışmadı: {e}", 502)
    metin = "\n".join([hikaye, *(f"Clip {i}: {n.strip()}" for i, n in enumerate(notlar, 1) if n.strip())]).strip()
    engel, acik = check_content_rules(g, g["hikaye"], metin, *g.get("notlar", []))
    if engel:
        return error_response(engel, 403)
    ek =  acik + read_prompt("scenario_opening")
    if g["hikaye"].strip():
        metin += f"\n\n(Original Turkish message: {g['hikaye'].strip()})"
    sureler, gorsel = [float(g["parca_sn"])] * int(g["parca_sayisi"]), request_image(g)

    def request_story_segments(c):
        parcalar = c.split_story(metin, sureler, gorsel, ek)
        return {"parcalar": [clean_tags(p) for p in parcalar], "sabit": c.translate(hikaye, gorsel=gorsel, sistem=SABIT_SISTEM) if hikaye else ""}
    try:
        result = await asyncio.to_thread(with_translator, request_story_segments, "Sahneler hazır")
    except (RuntimeError, OSError) as e:
        return error_response(str(e), 500)
    if oturum["durum"] == "acik":
        oturum["son"] = time.time()
    return web.json_response(result)


async def prepare_qwen_memory():
    """Cevirici 8 GB bos RAM ister; bosta duran ComfyUI model tutuyorsa yeniden baslatilir (/free Krea'yi bosaltmiyor). Sadece qwen_kullanilamaz gectikten sonra."""
    if oturum["durum"] != "acik" and not runtime_state.cevirici and psutil.virtual_memory().available < 8.5 * 2**30:
        write_log("Qwen için RAM yetmiyor, boşta duran ComfyUI yeniden başlatılıyor...")
        await asyncio.to_thread(restart_comfy_process)

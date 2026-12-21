"""
Zincir Web: Krea2 LoRA egitimi (musubi-tuner). studio_server.main() kur(app, modul) ile baglar.
Akis: klasordeki fotolar -> Qwen (Zincir Web'in 9B + mmproj) aciklama yazar, sayfada duzeltilir -> Egit:
  ComfyUI kuyrugu bossa bekci + ComfyUI kapanir -> VAE onbellek -> TE onbellek -> egitim -> LoRA models\\loras'a -> ComfyUI acilir.
Sabit Krea egitim ayarlari:
  taban Krea2 Raw int8 ConvRot (bf16 cevrilmis), 768 px, rank/alpha 32, 1000 adim, 200'de bir kayit, discrete_flow_shift 2.5,
  py_ek\\sitecustomize.py (MIOpen kapali, ONBELLEK_MATH_SDPA, TEK_SUREC_DIST), --split_attn, --blocks_to_swap 20.
  Bekci kapatilmaz: -Egitim modunda acilir, RAM sinirinda egitimi keser (PC kilitlenmesin).
Egitim log'unda tqdm adimi yok; ilerleme "epoch is incremented ... epoch: N" satirindan tahmin edilir (batch 1, repeat 1: adim ~ (N-1) * foto).
Sunucu egitim sirasinda yeniden baslarsa bu modul egitimi takip edemez (surec yine biter ama LoRA kopyalanmaz, ComfyUI acilmaz).
"""
from core.compatibility import legacy_parameters
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from io import BytesIO
from pathlib import Path

import psutil
from aiohttp import web
from PIL import Image, ImageOps

from generation import engine as pipeline_engine
from lora.paths import LORALAR, lora_files
from lora import catalog as lora_catalog  # LoRA notlari (bolme 6. adim; studio_server'den degil dogrudan)
from core import state as runtime_state  # calisan/cevirici/son_onizleme studio_server'de degil burada (bolme 2. adim)

K = Path(os.environ.get("STUDIO_LORA_TRAIN_ROOT") or Path.home() / "lora_egitim").expanduser().resolve()
PY = K / "venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
MUSUBI = K / "musubi-tuner"
PY_EK = K / "krea2_deneme" / "py_ek"  # sitecustomize.py: calisan ROCm duzeltmeleri
# Raw (SNOFS edit karisimi degil): -bf16: orijinal dosyanin F32 tensorleri RAM'i bitirip PC'yi kilitledi.
DIT = pipeline_engine.KOK / "models" / "diffusion_models" / "Krea2-Raw-int8-ConvRot-bf16.safetensors"
VAE = pipeline_engine.KOK / "models" / "vae" / "qwen_image_vae.safetensors"
TE = K / "models" / "qwen3vl_4b_bf16_yerel.safetensors"
BEKCI = pipeline_engine.KOK / "user" / "crashlog" / "watchdog.ps1"
UZANTI = {".png", ".jpg", ".jpeg", ".webp"}
AD = re.compile(r"[a-z0-9_]{2,32}")
# sabit tarif: 1024 bu makinede RAM'e sigmadi (bekci kesti), 768 ~9 sn/adim; 1000 adim 750'den iyi cikti
COZ, RANK, ADIM, KAYIT = 768, 32, 1000, 200

# Tek mod (kullanıcı, 2026-11-15): ne goruyorsa cekinmeden yazar; ciplaklik/eylem varsa acik ve klinik dille, yoksa normal.
ACIKLAMA_SISTEM = """You write one training caption for a LoRA of an adult person. The person is called "{tetik}".
If the person could be under 18, answer only: SKIP
Describe exactly what is visible, plainly and completely, in neutral words, without euphemisms, without leaving things out and without moral comments:
- clothing, and if any: what is uncovered (breasts, nipples, genitals, buttocks) or partly removed or pulled aside
- pose and body position, where the hands and legs are, what the person is doing, including any sexual act and who or what else is involved
- facial expression, shot type and framing, camera angle, setting/background and lighting
Never describe identity: no face shape, facial features, eye color, hair color or hairstyle, skin tone, body type or size, age or ethnicity.
Start with "{tetik}," and mention the name only once. Then describe the shot type, clothing, pose, expression, setting and light,
e.g. "{tetik}, medium shot, blue short-sleeved top, one hand touching her hair, bedroom background, daylight."
Write one or two plain English sentences, no intro, no quotes, no lists."""
# Aciklama tetikle baslar, kimlik tarifi icermez.

# Kavram/kural LoRA'si (ör. sacı tamamen kapatan esarp, 2026-12-05): tetik kurali ogrenir; kurali tarif etme,
# degisen her seyi (kisi, yuz, yas, esarp rengi/deseni, kiyafet, ortam) yaz ki tetige yapismasin. Kisiler farkli.
ACIKLAMA_KAVRAM = """You write one training caption for a concept LoRA. The concept is called "{tetik}" and every photo shows it.
If a person could be under 18, answer only: SKIP
The concept itself is learned by the word "{tetik}": never describe what makes it, and never mention hair at all.
Describe everything else that varies, plainly and specifically, so it does not stick to the concept:
- the person: approximate age, face, eye color, skin tone, expression, makeup, glasses or jewelry
- the visible color, pattern and fabric of the headscarf or garment, and the rest of the clothing
- pose, what the person is doing, shot type, camera angle, setting/background and lighting
Start with the shot type (close-up selfie, close-up portrait, medium shot, three-quarter body shot or full body shot) and mention "{tetik}" once,
e.g. "Medium shot of a woman in her thirties with green eyes and a soft smile wearing a navy paisley silk {tetik} and a beige trench coat, city street, overcast daylight."
Write one or two plain English sentences, no intro, no quotes, no lists."""

# Nesne LoRA'si (ör. bir urun, arac): nesnenin kendisini tarif etme (tetik ogrenir); aci, ortam, kisi, isik yaz.
ACIKLAMA_NESNE = """You write one training caption for an object LoRA. The object is called "{tetik}" and every photo shows it.
If a person could be under 18, answer only: SKIP
The object's look is learned by the word "{tetik}": never describe its shape, logo, text or design details.
Describe everything else that varies: which part or side of the object is shown, its color if it changes between photos, the camera angle and distance,
any people (age, clothing, what they do with it), the setting/background and the lighting.
Start with the shot type and mention "{tetik}" once, e.g. "Close-up of a woman's hand holding a {tetik} on a busy street, evening light."
Write one or two plain English sentences, no intro, no quotes, no lists."""

ACIKLAMA_TUR = {"kisi": ACIKLAMA_SISTEM, "kavram": ACIKLAMA_KAVRAM, "nesne": ACIKLAMA_NESNE}

w = None  # studio_server modulu (kur verir); ComfyUI/Qwen yardimcilari oradan
d = {"durum": None, "asama": "", "ad": None, "adim": 0, "toplam": 0, "foto": 0, "bas": None, "tikler": [],
     "kayitlar": [], "hata": None, "sonuc": None, "log": [], "iptal": False}
# durum: None | "hazirlaniyor" | "calisiyor" | "bitti" | "hata" | "iptal"
surec = None
aciklama_suruyor = 0


def is_running():
    """studio_server.is_var bunu sorar: egitim surerken sira yeni is baslatmasin (ComfyUI kapali, RAM egitimde)."""
    return d["durum"] in ("hazirlaniyor", "calisiyor")


def write_log(m):
    print("[LoRA egitimi]", m)
    d["log"] = (d["log"] + [f"{time.strftime('%H:%M:%S')}  {m}"])[-30:]


def error_response(m, kod=400):
    return web.json_response({"hata": m}, status=kod)


def training_photos(klasor):
    return sorted(p for p in klasor.iterdir() if p.is_file() and p.suffix.lower() in UZANTI)


@legacy_parameters(yol="path")
def resolve_training_folder(path):
    k = Path(str(path or "").strip().strip('"'))
    if not k.is_absolute() or not k.is_dir():
        raise ValueError("Klasör bulunamadı. Tam klasör yolunu yazın.")
    return k


@legacy_parameters(metin="text", tetik="trigger", tur="kind")
def normalize_caption(text, trigger, kind="kisi"):
    """Kisi: aciklama tetikle baslar, bossa sadece tetik kullanilir.
    Kavram/nesne: on ek yok, tetik cumlenin icinde isim olarak gecer ("wearing a navy silk fullhijab"); gecmiyorsa basa "<tetik>, " eklenir."""
    text = re.sub(r"\s+", " ", text or "").strip().strip('"')
    if kind in ("kavram", "nesne"):
        if not text:
            return trigger
        return text if trigger.lower() in text.lower() else f"{trigger}, {text}"
    on_ek = rf"^(?:Photo of\s+)?{re.escape(trigger)}(?=$|[\s,.])[\s,.]*"
    icerik = re.sub(on_ek, "", text, count=1, flags=re.IGNORECASE)
    return f"{trigger}, {icerik}" if icerik else trigger


# ---------- API: hazirlik ----------

async def inspect_training_folder(req):
    g = await req.json()
    try:
        k = resolve_training_folder(g.get("yol"))
    except ValueError as e:
        return error_response(str(e))
    items = []
    for p in training_photos(k):
        txt = p.with_suffix(".txt")  # klasorde hazir aciklama varsa onu getir
        items.append({"dosya": p.name, "aciklama": txt.read_text(encoding="utf-8", errors="replace").strip() if txt.exists() else ""})
    if not items:
        return error_response("Klasörde fotoğraf yok (png, jpg, webp).")
    return web.json_response({"yol": str(k), "fotolar": items})


klasor_sec_kilit = threading.Lock()


@legacy_parameters(baslangic="start_time")
def open_folder_picker(start_time):
    """PC ekraninda Windows klasor secme penceresi acar (sunucu masaustu oturumunda calisiyor); iptalde None."""
    import tkinter
    from tkinter import filedialog
    kok = tkinter.Tk()
    kok.withdraw()
    kok.attributes("-topmost", True)  # tarayicinin arkasinda kalmasin
    try:
        path = filedialog.askdirectory(parent=kok, title="LoRA eğitimi: fotoğraf klasörünü seç",
                                      initialdir=start_time if start_time and Path(start_time).is_dir() else str(Path.home() / "Pictures"))
    finally:
        kok.destroy()
    return str(Path(path)) if path else None


async def pick_training_folder(req):
    g = await req.json()
    if not klasor_sec_kilit.acquire(blocking=False):
        return error_response("Klasör penceresi zaten açık (PC ekranına bak).", 409)
    try:
        path = await asyncio.to_thread(open_folder_picker, str(g.get("yol") or "").strip().strip('"'))
    except Exception as e:
        return error_response(f"Klasör penceresi açılamadı: {e}", 500)
    finally:
        klasor_sec_kilit.release()
    return web.json_response({"yol": path})


async def training_thumbnail(req):
    try:
        k = resolve_training_folder(req.query.get("yol"))
    except ValueError:
        raise web.HTTPNotFound()
    p = k / Path(req.query.get("dosya", "")).name
    if p.suffix.lower() not in UZANTI or not p.is_file():
        raise web.HTTPNotFound()

    def resize_photo():
        im = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
        im.thumbnail((384, 384))
        b = BytesIO()
        im.save(b, "JPEG", quality=80)
        return b.getvalue()
    return web.Response(body=await asyncio.to_thread(resize_photo), content_type="image/jpeg", headers={"Cache-Control": "max-age=3600"})


# ---------- foto kontrolu (Qwen'siz, hizli): bulanik / birbirine cok benzeyen / dusuk cozunurluk ----------
BENZER_ESIK = 10   # dHash (64 bit) Hamming uzakligi; bu ve alti: ayni cekimden neredeyse ayni kare
BULANIK_ORAN = 0.35  # setin medyan keskinliginin bu oraninin altindaki foto "bulanik olabilir"


def measure_photo(p):
    """(gen, yuk, keskinlik, dhash). Keskinlik: 768 px'e kucultulmus gride Laplace varyansi, 4x4 parcanin en keskin
    ikincisi (arka plani bulanik portre cezalandirilmasin; tek gurultulu parca da kazanmasin)."""
    import numpy as np
    im = ImageOps.exif_transpose(Image.open(p))
    gen, yuk = im.size
    g = im.convert("L")
    o = 768 / max(gen, yuk)  # hepsi ayni olcege (kucuk foto buyutulur): kucuk kopya keskin gorunmesin
    g = g.resize((max(9, round(gen * o)), max(9, round(yuk * o))), Image.LANCZOS)
    a = np.asarray(g, dtype=np.float32)
    lap = a[:-2, 1:-1] + a[2:, 1:-1] + a[1:-1, :-2] + a[1:-1, 2:] - 4 * a[1:-1, 1:-1]
    h, w_ = lap.shape
    part = sorted((lap[i * h // 4:(i + 1) * h // 4, j * w_ // 4:(j + 1) * w_ // 4].var() for i in range(4) for j in range(4)), reverse=True)
    def dhash(x):
        k = np.asarray(x.resize((9, 8), Image.LANCZOS), dtype=np.int16)
        return int("".join("1" if b else "0" for b in (k[:, 1:] > k[:, :-1]).flatten()), 2)
    # aynalanmis kopya da yakalansin: ikinci hash yatay cevrilmis halden
    return gen, yuk, float(part[1]), (dhash(g), dhash(g.transpose(Image.FLIP_LEFT_RIGHT)))


@legacy_parameters(klasor="folder", dosyalar="files")
def check_photo(folder, files, decode):
    olc = {}
    for name_ in files:
        p = folder / Path(name_).name
        if p.suffix.lower() in UZANTI and p.is_file():
            try:
                olc[p.name] = measure_photo(p)
            except Exception:
                pass
    if not olc:
        return []
    sharpening_score = sorted(v[2] for v in olc.values())
    medyan = sharpening_score[len(sharpening_score) // 2]
    # benzer gruplar (union-find); grupta en keskin + en buyuk foto tutulur, digerleri elenebilir
    adlar = list(olc)
    ata = {a: a for a in adlar}
    kok = lambda a: a if ata[a] == a else kok(ata[a])
    for i, a in enumerate(adlar):
        for b in adlar[i + 1:]:
            if min(bin(olc[a][3][0] ^ h).count("1") for h in olc[b][3]) <= BENZER_ESIK:
                ata[kok(b)] = kok(a)
    gruplar = {}
    for a in adlar:
        gruplar.setdefault(kok(a), []).append(a)
    result = {a: {"dosya": a, "gen": olc[a][0], "yuk": olc[a][1], "keskin": round(olc[a][2] / medyan * 100) if medyan else 100,
                 "etiketler": [], "ele": False} for a in adlar}
    for a, (gen, yuk, k, _) in olc.items():
        if medyan and k < medyan * BULANIK_ORAN:
            result[a]["etiketler"].append("bulanık olabilir")
            result[a]["ele"] = True
        if min(gen, yuk) < decode:
            result[a]["etiketler"].append(f"düşük çözünürlük ({gen}×{yuk}, eğitim {decode} px)")
    # sayfa gruplari renkle gosterir, benzerlerin kucuk resmine tiklayinca o fotoya kaydirir
    no = 0
    for grup in gruplar.values():
        if len(grup) < 2:
            continue
        no += 1
        tut = max(grup, key=lambda a: (olc[a][2], olc[a][0] * olc[a][1]))
        for a in grup:
            result[a].update(grup=no, benzerler=[x for x in grup if x != a], tut=tut)
            if a != tut:
                result[a]["ele"] = True
    return list(result.values())


async def check_training_photos(req):
    g = await req.json()
    try:
        k = resolve_training_folder(g.get("yol"))
    except ValueError as e:
        return error_response(str(e))
    coz = COZ
    files = [str(x) for x in g.get("dosyalar") or []] or [p.name for p in training_photos(k)]
    return web.json_response({"fotolar": await asyncio.to_thread(check_photo, k, files, coz)})


def prepare_qwen_png(p):
    """Qwen'e 1024 px'e kucultulmus kopya: buyuk foto mmproj'u yavaslatir."""
    im = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
    im.thumbnail((1024, 1024))
    b = BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


async def caption_training_photos(req):
    """Tek fotonun aciklamasi; sayfa fotolari sirayla sorar (her biri islemcide ~20-60 sn)."""
    global aciklama_suruyor
    if is_running():
        return error_response("Eğitim sürüyor; 2D'ya RAM kalmaz.")
    g = await req.json()
    trigger = str(g.get("tetik") or "").strip()
    if not trigger:
        return error_response("Tetik kelime boş.")
    try:
        p = resolve_training_folder(g.get("yol")) / Path(str(g.get("dosya", ""))).name
    except ValueError as e:
        return error_response(str(e))
    if not p.is_file():
        return error_response("Foto bulunamadı.")
    # 2026-12-08: islemci yolu kaldirildi; Qwen GPU oturumu acik olmali
    if w.oturum["durum"] != "acik":
        return error_response("2D GPU oturumu kapalı; yeniden başlat.", 409)
    from translator import build_image_content
    sistem = ACIKLAMA_TUR.get(str(g.get("tur") or "kisi"), ACIKLAMA_SISTEM).format(tetik=trigger)

    def request_model_review(c):
        icerik = [build_image_content(prepare_qwen_png(p)), {"type": "text", "text": "Write the caption."}]
        return c.chat([{"role": "system", "content": sistem}, {"role": "user", "content": icerik}], 0.3, 320)
    aciklama_suruyor += 1
    try:
        from jobs import queue as job_queue  # burada: zincir_sira zincir_lora'yi import ediyor, dongu olmasin
        text = await asyncio.to_thread(job_queue.with_translator, request_model_review, None)
    except Exception as e:
        return error_response(f"Qwen: {e}", 500)
    finally:
        aciklama_suruyor -= 1
    if text.strip().upper().startswith("SKIP"):
        return error_response("2D bu fotoğrafı atladı (kişi reşit olmayabilir); bu fotoğrafı setten çıkar.", 422)
    return web.json_response({"aciklama": normalize_caption(text, trigger, str(g.get("tur") or "kisi"))})


# Qwen foto kontrolu: aciklamadan ayri tur (once kontrol, kotuleri cikar, sonra aciklama). Cevap sabit satirlar, kod ayristirir.
SORUN_SISTEM = """You check one photo for a face-identity LoRA training set of one adult person.
If the person could be under 18, answer only: SKIP
Otherwise answer with exactly these lines, each "key: yes" or "key: no":
face_hidden: the main person's face is not clearly visible (back of the head, covered by a mask, hand, hair or object, large sunglasses, or cut off by the frame). A side profile with the face visible is fine, answer no.
face_small: the face is very small in the image (person far away), so facial details are not visible
other_person: another person is clearly visible in the image
filter: heavy beauty filter or skin smoothing, cartoon or AR effect, or very strong color grading
text_logo: visible text, logo, watermark or printed words anywhere (clothing, image overlay, signs)
collage: a collage, screenshot with app interface, added border, or several images combined
Then one last line: note: up to 10 words about any other problem for training, or none"""
SORUN_AD = {"face_hidden": "yüz görünmüyor / kapalı", "face_small": "yüz çok küçük", "other_person": "başka kişi var",
            "filter": "filtre / efekt", "text_logo": "yazı / logo", "collage": "kolaj / ekran görüntüsü"}


def parse_photo_issues(metin):
    """Qwen cevabi -> (sorun etiketleri, not). Anlasilmayan satir yok sayilir."""
    satirlar = [(k.lower(), v.lower()) for k, v in re.findall(r"(\w+)\s*:\s*(yes|no)\b", metin, re.I) if k.lower() in SORUN_AD]
    if not satirlar:  # "sorun yok" diye gosterilmesin
        return [], "cevap anlaşılamadı: " + re.sub(r"\s+", " ", metin).strip()[:80]
    sorunlar = [SORUN_AD[k] for k, v in satirlar if v == "yes"]
    m = re.search(r"note\s*:\s*(.+)", metin, re.I)
    not_ = m.group(1).strip().strip(".") if m else ""
    return list(dict.fromkeys(sorunlar)), ("" if not_.lower() in ("none", "no", "n/a", "") else not_[:120])


async def detect_training_photo_issues(req):
    """Tek fotoyu Qwen'e kontrol ettirir; sayfa fotolari sirayla sorar."""
    global aciklama_suruyor
    if is_running():
        return error_response("Eğitim sürüyor; 2D'ya RAM kalmaz.")
    g = await req.json()
    try:
        p = resolve_training_folder(g.get("yol")) / Path(str(g.get("dosya", ""))).name
    except ValueError as e:
        return error_response(str(e))
    if not p.is_file():
        return error_response("Foto bulunamadı.")
    if w.oturum["durum"] != "acik":
        return error_response("2D GPU oturumu kapalı; yeniden başlat.", 409)
    from translator import build_image_content

    def request_model_review(c):
        icerik = [build_image_content(prepare_qwen_png(p)), {"type": "text", "text": "Check this photo."}]
        return c.chat([{"role": "system", "content": SORUN_SISTEM}, {"role": "user", "content": icerik}], 0.1, 160)
    aciklama_suruyor += 1  # egitim baslatma ve ComfyUI sirasi icin aciklama yazmakla ayni sayilir
    runtime_state.kut_cpu["aktif"] += 1
    try:
        from jobs import queue as job_queue  # burada: zincir_sira zincir_lora'yi import ediyor, dongu olmasin
        text = await asyncio.to_thread(job_queue.with_translator, request_model_review, None)
    except Exception as e:
        return error_response(f"Qwen: {e}", 500)
    finally:
        aciklama_suruyor -= 1
        runtime_state.kut_cpu["aktif"] -= 1
    if text.strip().upper().startswith("SKIP"):
        return web.json_response({"sorunlar": ["reşit olmayabilir: setten çıkar"], "not": "", "ham": text[:400]})
    sorunlar, not_ = parse_photo_issues(text)
    return web.json_response({"sorunlar": sorunlar, "not": not_, "ham": text[:400]})


# ---------- API: egitim ----------

async def start_request(req):
    g = await req.json()
    coz = g.get("coz", COZ)
    if type(coz) is not int or coz not in (640, COZ):
        return error_response("Egitim cozunurlugu 640 veya 768 olmali.")
    step = g.get("adim", ADIM)
    if type(step) is not int or step < 1:
        return error_response("Egitim adimi pozitif bir tam sayi olmali.")
    name = str(g.get("ad") or "").strip().lower()
    tetik = str(g.get("tetik") or "").strip()
    if not AD.fullmatch(name):
        return error_response("LoRA adı 2-32 karakter: küçük harf, rakam, alt çizgi.")
    if not tetik:
        return error_response("Tetik kelime boş.")
    try:
        k = resolve_training_folder(g.get("yol"))
    except ValueError as e:
        return error_response(str(e))
    ogeler = [(k / Path(str(o.get("dosya", ""))).name, normalize_caption(o.get("aciklama"), tetik, str(g.get("tur") or "kisi"))) for o in g.get("fotolar") or []]
    ogeler = [(p, a) for p, a in ogeler if p.suffix.lower() in UZANTI and p.is_file()]
    if len(ogeler) < 3:
        return error_response("En az 3 foto gerekli.")
    file = f"krea2_{name}.safetensors"
    grup = "character" if (g.get("tur") or "kisi") == "kisi" else "style"
    target = lora_files().get(file, LORALAR / "krea" / grup / file)
    eski_kayit = list((K / "output" / name).glob(f"krea2_{name}*.safetensors"))
    if (target.exists() or eski_kayit) and not g.get("uzerine"):
        ne = target.name if target.exists() else f"{name} adlı önceki eğitimin ara kayıtları"
        return error_response(f"{ne} zaten var; başka ad seç ya da üzerine yaz (eski LoRA ve ara kayıtları silinir).", 409)
    for path in (PY, DIT, VAE, TE, PY_EK / "sitecustomize.py", BEKCI):
        if not path.exists():
            return error_response(f"Bulunamadı: {path}", 500)
    if is_running():
        return error_response("Zaten bir eğitim sürüyor.", 409)
    if aciklama_suruyor:
        return error_response("2D hâlâ açıklama yazıyor; bitince başlat.", 409)
    # ComfyUI'da (ya da sitede) is varsa reddet: egitim ComfyUI'i kapatir
    from generation import comfy as comfy_service  # burada: zincir_comfy zincir_lora'yi import ediyor, dongu olmasin
    if comfy_service.has_running_job() or w.sira or runtime_state.calisan or await asyncio.to_thread(comfy_service.is_comfy_job_queued):
        return error_response("ComfyUI'da ya da sırada iş var; bitince başlat (eğitim ComfyUI'ı kapatır).", 409)
    if is_running():  # yukaridaki await sirasinda ikinci bir Egit istegi baslatmis olabilir
        return error_response("Zaten bir eğitim sürüyor.", 409)
    d.update(durum="hazirlaniyor", asama="Hazırlanıyor", ad=name, adim=0, toplam=step, foto=len(ogeler), bas=time.time(),
             tikler=[], kayitlar=[], hata=None, sonuc=None, log=[], iptal=False)
    threading.Thread(target=egit, args=(name, tetik, ogeler, step, coz, target), daemon=True).start()
    return web.json_response({"ok": True})


async def cancel_request(request):
    if not is_running():
        return error_response("Süren eğitim yok.")
    d["iptal"] = True
    terminate_training_process()
    write_log("İptal istendi.")
    return web.json_response({"ok": True})


def training_status_summary():
    gecen = time.time() - d["bas"] if d["bas"] else 0
    kalan = None
    tik = d.get("tikler") or []
    if len(tik) >= 2:  # en az bir tam epoch olculdu: sn/adim * kalan adim, son satirdan beri gecen dusulur
        (t0, a0), (t1, a1) = tik[0], tik[-1]
        kalan = max(0, (t1 - t0) / (a1 - a0) * (d["toplam"] - a1) - (time.time() - t1))
    return ({k: d[k] for k in ("durum", "asama", "ad", "adim", "toplam", "foto", "kayitlar", "hata", "sonuc", "log")}
            | {"gecen_sn": int(gecen), "kalan_sn": int(kalan) if kalan else None, "aciklama": aciklama_suruyor > 0})


async def status_request(request):
    return web.json_response(training_status_summary())


# ---------- egitim is parcacigi ----------

def terminate_training_process():
    if surec and surec.poll() is None:
        try:
            p = psutil.Process(surec.pid)
            for c in p.children(recursive=True) + [p]:
                c.kill()
        except psutil.Error:
            pass


def write_training_config(cfg, data, cache, decode):
    path = lambda p: p.as_posix()
    cfg.write_text(f"""# Zincir Web LoRA egitimi ({time.strftime('%Y-%m-%d %H:%M')})
[general]
resolution = [{decode}, {decode}]
caption_extension = ".txt"
batch_size = 1
enable_bucket = true
bucket_no_upscale = false

[[datasets]]
image_directory = "{path(data)}"
cache_directory = "{path(cache)}"
num_repeats = 1
""", encoding="utf-8")


def run_training(name_, komut, log, env, ilerleme=None):
    """Musubi betigini calistirir; ilerleme(satir) log'un her yeni parcasinda cagrilir. Hata ya da iptalde RuntimeError."""
    global surec
    if d["iptal"]:
        raise RuntimeError("iptal")
    write_log(name_ + " başladı.")
    with open(log, "w", encoding="utf-8", errors="replace") as f:
        surec = subprocess.Popen([str(PY), *komut], cwd=MUSUBI, env=env, stdout=f, stderr=subprocess.STDOUT,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    okunan = 0
    while surec.poll() is None:
        time.sleep(5)
        if ilerleme:
            text = log.read_text(encoding="utf-8", errors="replace")
            ilerleme(text[okunan:])
            okunan = len(text)
    if ilerleme:
        ilerleme(log.read_text(encoding="utf-8", errors="replace")[okunan:])
    if d["iptal"]:
        raise RuntimeError("iptal")
    if surec.returncode != 0:
        last = [s for s in log.read_text(encoding="utf-8", errors="replace").splitlines() if s.strip() and "bitsandbytes" not in s][-3:]
        neden = ""
        try:  # bekci -Egitim RAM sinirinda surec oldurduyse log'a "LIMIT (egitim)" yazar; asil sebebi soyle
            if any("LIMIT (egitim)" in x for x in (BEKCI.parent / "watchdog.log").read_text(encoding="utf-8", errors="replace").splitlines()[-6:]):
                neden = "Bekçi RAM sınırında durdurdu (RAM yetmedi). "
        except OSError:
            pass
        raise RuntimeError(f"{neden}{name_} hata verdi (kod {surec.returncode}): {' | '.join(last)[:400]}")
    write_log(name_ + " bitti.")


@legacy_parameters(tetik="trigger", hedef="target")
def egit(ad, trigger, ogeler, adim, decode, target):
    rank = RANK
    cikti = K / "output" / ad
    data, cache, cfg = K / "veri" / ad, K / "cache" / ad, cikti / "dataset.toml"
    comfy_kapandi = False
    try:
        # 1) veri: eski set silinir, fotolar PNG + aciklama txt olarak yazilir
        for k in (data, cache):
            shutil.rmtree(k, ignore_errors=True)
            k.mkdir(parents=True)
        cikti.mkdir(parents=True, exist_ok=True)
        # ayni adla yeniden egitim (uzerine yaz onaylandi): eski ara kayitlar yenileriyle karismasin, eski LoRA kullanilmasin
        for p in [*cikti.glob(f"krea2_{ad}*.safetensors"), target]:
            p.unlink(missing_ok=True)
        for i, (p, aciklama) in enumerate(ogeler, 1):
            ImageOps.exif_transpose(Image.open(p)).convert("RGB").save(data / f"{i:03d}.png")
            (data / f"{i:03d}.txt").write_text(aciklama, encoding="utf-8")
        write_training_config(cfg, data, cache, decode)
        write_log(f"{len(ogeler)} foto + açıklama yazıldı: {data}")

        # 2) ComfyUI + Qwen + normal bekci kapanir (RAM/VRAM egitime); bekci -Egitim modunda yeniden acilir:
        #    musubi'yi izler, RAM/commit sinirinda oldurur + telefona bildirir (2026-11-15: korumasiz 1024 denemesi PC'yi kilitledi)
        d["asama"] = "ComfyUI kapatılıyor"
        w.close_translator()
        from generation import comfy as comfy_service  # burada: zincir_comfy zincir_lora'yi import ediyor, dongu olmasin
        comfy_service.stop_processes(comfy_service.BEKCI_SURECI)
        comfy_service.stop_processes(*comfy_service.COMFY_SURECI)
        comfy_kapandi = True
        time.sleep(5)  # surucu VRAM'i geri versin
        comfy_service.start_background_worker("Bekci - LoRA egitimi", BEKCI, arg="-Egitim")
        write_log("Bekçi eğitim modunda açıldı (RAM sınırında eğitimi keser).")
        d["durum"] = "calisiyor"

        env = dict(os.environ, PYTHONPATH=str(PY_EK), PYTORCH_CUDA_ALLOC_CONF="", PYTORCH_ALLOC_CONF="",
                   USE_LIBUV="0", ONBELLEK_MATH_SDPA="1", PYTHONIOENCODING="utf-8")
        d["asama"] = "1/3 Görsel önbelleği (VAE)"
        run_training("VAE önbelleği", ["src/musubi_tuner/krea2_cache_latents.py", "--dataset_config", str(cfg), "--vae", str(VAE)],
                 cikti / "onbellek_latent.log", env)
        d["asama"] = "2/3 Metin önbelleği (Qwen3-VL 4B)"
        run_training("Metin önbelleği", ["src/musubi_tuner/krea2_cache_text_encoder_outputs.py", "--dataset_config", str(cfg),
                                     "--text_encoder", str(TE)], cikti / "onbellek_metin.log", env)

        d["asama"] = "3/3 Eğitim (model yükleniyor)"
        kayit_aralik = KAYIT
        epoch = re.compile(r"epoch is incremented\. current_epoch: \d+, epoch: (\d+)")

        # veri yukleyici bir epoch onden gidiyor: "epoch: N" satiri, N-2 epoch gercekten bittiginde basiliyor
        # (2026-11-15 olcumu: epoch 1 ve 2 satirlari egitim baslamadan, epoch 3 ilk 36 adimdan sonra). Hiz, satirlar
        # arasindaki surelerden; epoch 3'ten once tahmin yok (yoksa kalan sure her saniye buyuyordu).
        def ilerleme(yeni):
            nolar = [int(x) for x in epoch.findall(yeni)]
            if nolar:
                d["adim"] = min(adim, max(0, nolar[-1] - 2) * len(ogeler))
                d["asama"] = "3/3 Eğitim"
                if nolar[-1] >= 3 and (not d["tikler"] or d["tikler"][-1][1] != d["adim"]):
                    d["tikler"].append((time.time(), d["adim"]))
            d["kayitlar"] = sorted(p.name for p in cikti.glob(f"krea2_{ad}-step*.safetensors"))
        run_training("Eğitim", ["src/musubi_tuner/krea2_train_network.py",
                            "--dit", str(DIT), "--vae", str(VAE), "--dataset_config", str(cfg),
                            "--sdpa", "--split_attn", "--mixed_precision", "bf16",
                            "--timestep_sampling", "shift", "--weighting_scheme", "none", "--discrete_flow_shift", "2.5",
                            "--optimizer_type", "adamw", "--learning_rate", "1e-4", "--gradient_checkpointing",
                            "--convrot_int8", "--blocks_to_swap", "26", "--block_swap_h2d_only",  # 20 -> 26 (Krea2 max): 20 ile VRAM tasip paylasilan bellege 9-14 GB gidiyordu (musubi #1071)
                            "--max_data_loader_n_workers", "0",  # 1: Windows ayri surec acar, RAM'i bitirdi (musubi #985)
                            "--network_module", "networks.lora_krea2", "--network_dim", str(rank), "--network_alpha", str(rank),
                            "--max_train_steps", str(adim), "--save_every_n_steps", str(kayit_aralik), "--seed", "42",
                            "--output_dir", str(cikti), "--output_name", f"krea2_{ad}"],
                 cikti / "egitim.log", dict(env, TEK_SUREC_DIST="1"), ilerleme)

        last = cikti / f"krea2_{ad}.safetensors"
        if not last.exists():
            raise RuntimeError(f"Eğitim bitti ama {last.name} yok.")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(last, target)
        try:  # tetik kelime LoRA notuna: Krea'da LoRA secilince prompta kendiliginden girer
            notlar = lora_catalog.lora_notes()
            notlar[target.stem] = {**notlar.get(target.stem, {}), "tetik": trigger,
                                  "not": f"Kendi eğitimin: {len(ogeler)} foto, {adim} adım, {decode} px, rank {rank}. Krea2 sansürsüz ile güç 1.0.",
                                  "varsayilan_guc": 1.0}
            lora_catalog.LORA_NOTLAR.write_text(json.dumps(notlar, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception as e:
            write_log(f"LoRA notu yazılamadı: {e}")
        d.update(adim=adim, durum="bitti", sonuc=target.name, asama="Bitti")
        write_log(f"LoRA hazır: models\\loras\\{target.name} (ara kayıtlar {cikti})")
        pipeline_engine.notify_phone("LoRA eğitimi bitti", f"{target.name} hazır. Tetik: {trigger}", f"http://{w.local_ip()}")
    except Exception as e:
        if d["iptal"]:
            d.update(durum="iptal", asama="İptal edildi")
            write_log("Eğitim iptal edildi.")
        else:
            d.update(durum="hata", hata=str(e), asama="Hata")
            write_log(f"HATA: {e}")
            pipeline_engine.notify_phone("LoRA eğitimi hata verdi", str(e)[:150], f"http://{w.local_ip()}")
    finally:
        terminate_training_process()
        if comfy_kapandi:
            try:
                from generation import comfy as comfy_service  # burada: zincir_comfy zincir_lora'yi import ediyor, dongu olmasin
                comfy_service.start_comfy_process()  # baslatici bekciyi de acar
            except Exception as e:
                write_log(f"ComfyUI açılamadı: {e}")


# ---------- Otomatik foto secimi (deneysel; yuz kontrolu yok) ----------

secim_durum = {"durum": None, "asama": "", "cikti": None, "hata": None}


def log_selection(m):
    """Secim adimlarini hem konsola hem kartta gorunen log'a yazar (son 200 satir)."""
    satir = f"{time.strftime('%H:%M:%S')}  {m}"
    print("[Secim]", m)
    secim_durum["log"] = (secim_durum.get("log") or [])[-199:] + [satir]


def run_background_selection(k, gpu=False):
    """Kopya elenmis fotolar icin Qwen kadraj+kalite analizi, sonra kota secimi ve HTML sonucu."""
    import sys as _sys
    from jobs import queue as job_queue
    from lora import selection as s
    from translator import build_image_content
    maintenance_path = str(Path(__file__).resolve().parents[2] / "maintenance")
    if maintenance_path not in _sys.path:
        _sys.path.insert(0, maintenance_path)
    import run_photo_selection
    try:
        if gpu:  # GPU oturumunun acilmasini bekle (api_secim sirayaya koydu)
            bitis = time.time() + 1500
            while runtime_state.oturum["durum"] != "acik":
                if runtime_state.oturum.get("hata") or time.time() > bitis:
                    raise RuntimeError(f"2D GPU açılamadı: {runtime_state.oturum.get('hata') or 'zaman aşımı'}")
                time.sleep(5)
            secim_durum["asama"] = "GPU hazır, analiz başlıyor"
            log_selection("2D GPU oturumu hazır")
        log_selection(f"Klasor taraniyor: {k}")
        record_data = s.scan_photos(k)
        kalan, _ = s.remove_duplicates(record_data)
        log_selection(f"{len(record_data)} foto bulundu, {len(record_data) - len(kalan)} kopya elendi, {len(kalan)} analiz edilecek")
        # Yuz var mi: insightface (CPU, lora venv'i). Qwen'in "yakin portre" tahminini bu duzeltir.
        yuz_json = Path(os.environ.get("TEMP", ".")) / "zincir_yuz_tespit.json"
        yuz = {}
        log_selection("Yuz tespiti basliyor (insightface, DirectML/CPU)")
        try:
            subprocess.run([str(PY), str(Path(__file__).resolve().parents[2] / "maintenance" / "detect_faces.py"),
                            str(k), str(yuz_json)] + [x["dosya"] for x in kalan], check=True, timeout=1800)
            yuz = {r["dosya"]: r for r in json.loads(yuz_json.read_text(encoding="utf-8"))}
            log_selection(f"Yuz tespiti tamam: {sum(1 for r in yuz.values() if r['yuz'])} foto yuz iceriyor")
        except Exception as e:
            log_selection(f"Yuz tespiti calismadi (Qwen tahminiyle devam): {e}")
        analiz = []
        for i, kay in enumerate(kalan, 1):
            if secim_durum.get("iptal"):
                raise RuntimeError("Kullanıcı durdurdu")
            secim_durum["asama"] = f"Analiz {i}/{len(kalan)}"
            if i == 1 or i % 25 == 0 or i == len(kalan):
                log_selection(f"Qwen analizi: {i}/{len(kalan)}")
            p = k / kay["dosya"]

            def sor(c, p=p):
                icerik = [build_image_content(prepare_qwen_png(p)), {"type": "text", "text": "Analyze this photo."}]
                return c.chat([{"role": "system", "content": s.ANALIZ_SISTEM}, {"role": "user", "content": icerik}], 0.2, 80)
            runtime_state.kut_cpu["aktif"] += 1
            try:
                text = job_queue.with_translator(sor, None)
            finally:
                runtime_state.kut_cpu["aktif"] -= 1
            a = s.parse_analysis(text)
            r = yuz.get(kay["dosya"])
            if r is not None:  # tespit kesin: yuz yoksa yakin portre olamaz
                a["yuz"] = r["yuz"]
                if not r["yuz"] and a["kadraj"] == "yakin_portre":
                    a["kadraj"] = "bilinmiyor"
            analiz.append({"dosya": kay["dosya"], **a, "ham": text})
        output = k.parent / (k.name + "_secim")
        output.mkdir(exist_ok=True)
        (output / "analiz.json").write_text(json.dumps(analiz, ensure_ascii=False, indent=1), encoding="utf-8")
        log_selection(f"Analiz tamam ({len(analiz)} foto), sonuc hazirlaniyor")
        secim_durum["asama"] = "Sonuç hazırlanıyor (kalite ve sayfa)"
        _sys.argv = ["run_photo_selection", str(k), str(output / "analiz.json")]
        run_photo_selection.main()
        log_selection("index.html yazildi")
        secim_durum["asama"] = "Önizlemeler hazırlanıyor"
        # UI'da gostermek icin sonuc listesi: kucuk (160 px) JPEG'ler data URL olarak
        import base64

        def kucuk(p):
            try:
                im = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
                im.thumbnail((160, 160))
                b = BytesIO()
                im.save(b, "JPEG", quality=70)
                return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
            except Exception:
                return ""
        kayit2 = s.scan_photos(k)
        for kay in kayit2:
            kay.update(next((x for x in analiz if x["dosya"] == kay["dosya"]), {}))
        kalan2, elenen2 = s.remove_duplicates(kayit2)  # (yuz tespiti analiz asamasinda; asagida)
        secilen2, eksik2 = s.select_by_quota(kalan2)
        secilen_ad = {x["dosya"] for x in secilen2}
        secilmeyen2 = [x for x in kalan2 if x["dosya"] not in secilen_ad]
        sonuc = ([{"dosya": x["dosya"], "durum": "secilen", "kadraj": x.get("kadraj"), "kalite": x.get("kalite"),
                   "neden": x.get("neden"), "thumb": kucuk(k / x["dosya"])} for x in secilen2]
                 + [{"dosya": x["dosya"], "durum": "secilmedi", "kadraj": x.get("kadraj"), "kalite": x.get("kalite"),
                     "neden": "kota dışı (daha düşük kaliteli ya da kota dolu)", "thumb": kucuk(k / x["dosya"])}
                    for x in secilmeyen2]
                 + [{"dosya": x["dosya"], "durum": "elenen", "neden": x.get("neden"), "thumb": kucuk(k / x["dosya"])}
                    for x in elenen2])
        secim_durum.update(durum="bitti", asama="", cikti=str(output / "index.html"), eksik=eksik2, sonuc=sonuc)
        log_selection(f"Bitti: {sum(1 for x in sonuc if x['durum'] == 'secilen')} secildi, "
               f"{sum(1 for x in sonuc if x['durum'] == 'secilmedi')} seçilmedi (kota dışı), "
               f"{sum(1 for x in sonuc if x['durum'] == 'elenen')} kopya elendi")
    except Exception as e:
        secim_durum.update(durum="hata", hata=str(e))
        log_selection(f"HATA: {e}")


async def select_training_photos(req):
    if is_running() or aciklama_suruyor or secim_durum["durum"] == "calisiyor":
        return error_response("Eğitim, açıklama veya seçim zaten sürüyor.")
    g = await req.json()
    try:
        k = resolve_training_folder(g.get("yol"))
    except ValueError as e:
        return error_response(str(e))
    gpu = True  # 2026-12-08: islemci yolu kaldirildi, secim hep GPU'da
    if gpu and runtime_state.oturum["durum"] != "acik" and not runtime_state.oturum["durum"]:
        # GPU oturumu kapaliysa otomatik sıraya koy (ComfyUI kapanir); secim_bg acilmasini bekler
        from jobs import queue as zs
        zs.enqueue_job("qwen", "2D sohbeti (GPU, ComfyUI kapanır)", zs.start_session)
        runtime_state.oturum.update(durum="sirada", hata=None)
    secim_durum.update(durum="calisiyor", asama="GPU açılıyor..." if gpu else "Başladı", cikti=None, hata=None, sonuc=None, eksik=None, log=[], iptal=False)
    log_selection(f"Secim basladi ({'GPU' if gpu else 'CPU'}): {k}")
    threading.Thread(target=run_background_selection, args=(k, gpu), daemon=True).start()
    return web.json_response({"ok": True})


async def training_selection_status(request):
    return web.json_response(secim_durum)


async def cancel_training_selection(request):
    """Calisan secimi durdurur: bir sonraki fotodan once kontrol edilir."""
    if secim_durum["durum"] != "calisiyor":
        return error_response("Çalışan seçim yok.")
    secim_durum["iptal"] = True
    return web.json_response({"ok": True})


def register_routes(app, module):
    global w
    w = module
    app.add_routes([
        web.post("/api/lora_egitim/klasor", inspect_training_folder),
        web.get("/api/lora_egitim/kucuk", training_thumbnail),
        web.post("/api/lora_egitim/klasor_sec", pick_training_folder),
        web.post("/api/lora_egitim/aciklama", caption_training_photos),
        web.post("/api/lora_egitim/kontrol", check_training_photos),
        web.post("/api/lora_egitim/sorun", detect_training_photo_issues),
        web.post("/api/lora_egitim/baslat", start_request),
        web.post("/api/lora_egitim/iptal", cancel_request),
        web.post("/api/lora_egitim/secim", select_training_photos),
        web.get("/api/lora_egitim/secim_durum", training_selection_status),
        web.post("/api/lora_egitim/secim_iptal", cancel_training_selection),
        web.get("/api/lora_egitim/durum", status_request),
    ])

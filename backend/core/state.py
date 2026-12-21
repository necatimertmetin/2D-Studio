"""Zincir Web'in paylasilan durumu: yollar, sabitler, sira/is durumu ve logla.
studio_server.py bolme 2. adim (2026-11-25): yeniden atanan global'ler burada, digerleri ortak.x diye okur/yazar.
Bu modul studio_server'i import etmez (studio_server __main__ olarak calisir)."""
import json
from pathlib import Path
import re
import socket
import threading
import time

from PIL import Image, ImageOps
from aiohttp import web

from media import png_metadata as png_detay
from generation import engine as pipeline_engine
from core.krea_timing import count_characters, estimate_tokens, sampling_multiplier


ISLER = pipeline_engine.KOK / "zincir_isler"
BEKCI = pipeline_engine.KOK / "user" / "crashlog"
CIKTI = pipeline_engine.OUTPUT.resolve()
GIRDI = (pipeline_engine.KOK / "input").resolve()
# zincirin kare dokumleri ve parca videolari; zincir galeride birlesik videosuyla tek oge olarak gorunur
ZINCIR_CIKTILARI = (CIKTI / "zincir", CIKTI / "video" / "zincir")
# cop kutusu (2026-11-29): galeriden silinen ciktilar ve zincirler buraya tasinir; galeri, oto silme ve diger taramalar burayi gormez
COP = CIKTI / "_cop"
# galeri kucuk resimleri: telefon 100+ video/PNG'yi tam boy yuklerken donuyordu
KAPAK = pipeline_engine.KOK / "user" / "zincir_kapak"
CIKTI_UZANTI = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".webm"}
# 360 panoramalar (2:1 equirect); VR icin stereo ve derinlik turevleri yanlarinda durur, galeride sadece asil gorunur
PANO = CIKTI / "vr" / "pano"
PANO_TUREV = ("_360_TB", "_180x180_LR", "_derinlik")
IS_ADI = re.compile(r"\d{8}-\d{6}")

GIRDILI_DUGUM = re.compile(r"load|ipadapter|pulid|instantid|reactor|faceid", re.I)  # kaynak gorsel alan her dugum T2I'yi bozar
BOS_LATENT = re.compile(r"empty.*latent", re.I)
PROFILLER = pipeline_engine.KOK / "user" / "zincir_profiller.json"  # telefon ve PC ayni profilleri gorsun
PROFIL_ALANLARI = {"parca_sayisi": int, "parca_sn": float, "renk": float, "model": str, "mp": float,
                   "loralar": lambda d: {str(k): float(v) for k, v in d.items()},  # secili ek LoRA'lar {ad: guc}
                   # anahtar kare (karakter koruma); bilinmeyen model k2e olur
                   "anahtar_acik": bool, "anahtar_onay": bool,
                   "anahtar_model": lambda m: m if m in pipeline_engine.ANAHTAR_MODELLER else "k2e"}
# begenilen promptlar; "gizli": silinen promptlar, sayilari OTO_BEGEN'i gecse de kendiliginden geri gelmez
PROMPTLAR = pipeline_engine.KOK / "user" / "zincir_promptlar.json"
OTO_BEGEN = 7  # ayni prompt ve modelle bu kadar cikti uretilince begenilenlere kendiliginden girer
PUANLAR = pipeline_engine.KOK / "user" / "zincir_puanlar.json"  # "is/<ad>" ya da "cikti/<yol>" -> 1 / -1; hangi ayarlarin tuttugunu sonra bulmak icin
DUZENLEME_SN = 30 * 60  # siradaki is duzenlenirken sira bu kadar bekler; sayfa kapanip duzenleme yarim kalirsa sira durmasin
SIRA_DOSYA = pipeline_engine.KOK / "user" / "zincir_sira.json"  # site, ComfyUI ya da PC kapanip acilinca sira kaldigi yerden surer
SIRA_GIRDI = pipeline_engine.KOK / "user" / "zincir_sira"  # siradaki duzenleme ve hareket aktarma islerinin gorselleri
# AMD'de ComfyUI modele bos VRAM'in %40'ini ayiriyor, buyuk videoda sampler VRAM'i RAM'e tasirip 3-4 kat yavasliyor.
# Bekci tasmayi bu kadar gorurse telefona bildirilir.
TASMA_SN = 60

durum = {"klasor": None, "calisiyor": False, "hata": None, "log": [], "anahtar": None}  # anahtar: [n, toplam] kare uretilirken
son_durdurulan = {}
# zincire bagli olmayan isler (gorsel duzenleme, cikti videosuna ses): "tur" duzenle | ses, "sonuc" output altindaki yol
# "parca" [i, n]: parca parca islenen videoda (buyut, rife) su anki parca
yan = {"tur": None, "calisiyor": False, "hata": None, "sonuc": None, "tahmin_sn": None, "bas": None, "parca": None, "grup": None}
baslayanlar = {}  # sira id -> baslayan isin tarifi (son 20); hatayla duran is "Yeniden dene" ile geri konur
DUZEN_SERI = {}  # grup -> o serinin (seed secenegi) biten gorselleri; "Son is" karti sadece sonuncuyu tutuyordu
son_onizleme, onizleme_no = None, 0  # ComfyUI'in yolladigi en son ara kare (JPEG); sayac her yenisinde artar
cevirici, cevirici_son, cevirici_kilit = None, 0.0, threading.Lock()
# Qwen oturumu: sohbet ve bolme icin Qwen GPU'da; sira gelince bekci ve ComfyUI kapanir, bitince ComfyUI geri acilir.
# durum: None | "sirada" | "aciliyor" | "acik" | "kapaniyor"; son: en son sohbet/bolme istegi
oturum = {"durum": None, "bitir": False, "son": 0.0, "hata": None}
# 2026-11-25: "Qwen'i islemcide ac" ile sohbet GPU'ya hic gecmeden islemcide kalir; Qwen'i kapat tusuna kadar acik durur
kut_cpu_sabit = {"acik": False}
kut_cpu = {"aktif": 0}  # Qwen sohbeti/kontrolu islemcide calisirken >0: sira yeni is baslatmaz (ikisine RAM yetmez)
OTURUM_BOSTA_SN = 10 * 60
# ComfyUI'a gitmeden bekleyen isler; sira_yurut ComfyUI bosalinca bastakini baslatir
sira, sira_no = [], 0
calisan = None  # siradan baslamis, bitmemis is; PC ya da site kapanirsa sira acilinca bastan yeniden baslar
# Islemcideki fotograftan uretim isi GPU sirasini beklemez, ayri yuvada calisir (2026-11-19). Ikisine RAM yetmeyebilir:
# ComfyUI calisirken ancak bu kadar bos RAM varsa baslar, yoksa RAM bosalana ya da ComfyUI bosalana kadar sirada kalir.
cpu_calisan = None
FOTO_CPU_RAM = 9 * 2**30


# Bu ComfyUI'a en son yuklenen Krea turu (krea / k2e / k2e_genel). Ayni 13 GB Krea checkpoint'i baska LoRA ya da
# merge ile tekrar yuklenince eskisi RAM'den cikmiyor (comfy 28 GB, bekci kapatti); tur degisince ComfyUI yeniden baslar.
son_krea = None
son_krea_lorali = False  # son Krea isinde ek LoRA vardi (krea_hazirla)


def write_log(m):
    print(m)
    durum["log"] = (durum["log"] + [f"{time.strftime('%H:%M:%S')}  {m.strip()}"])[-40:]


# kucuk ortak yardimcilar (bolme 3. adim): zincir_comfy ve studio_server ikisi de kullanir
def close_translator(idle_seconds=0):
    global cevirici
    with cevirici_kilit:
        if cevirici and time.time() - cevirici_son >= idle_seconds:
            cevirici.close()
            cevirici = None


def write_output_metadata(output, metadata):
    """Ciktinin nasil yapildigi. PNG: icine "zincir" iTXt chunk'i (yan dosya olusturulmaz).
    Video ve digerleri: yanina <ad>.zincir.json (mp4'e gommek remux ister); cikti_sil ayni adli dosyalarla birlikte siler."""
    yan_ = output.parent / f"{output.stem}.zincir.json"
    if output.suffix.lower() == ".png":
        try:
            png_detay.write(output, metadata)
            yan_.unlink(missing_ok=True)  # eski yan dosya kalmasin; okuma once PNG'ye bakar
            return
        except (OSError, ValueError) as e:  # yazilamazsa bilgi kaybolmasin: eski yol
            write_log(f"Detay PNG'ye yazılamadı ({output.name}: {e}); yan dosyaya yazıldı.")
    yan_.write_text(json.dumps(metadata, ensure_ascii=False, indent=1), encoding="utf-8")


_detay_onbellek = {}


def read_output_metadata(output):
    """detay_yaz'in yazdigi; once PNG'nin icine, yoksa eski <ad>.zincir.json yan dosyasina bakar. Hic yoksa None.
    Galeri her acilista butun ciktilara bakar: (yol, boyut, mtime) degismedikce tekrar okunmaz."""
    try:
        st = output.stat()
    except OSError:
        return None
    key = (str(output), st.st_size, st.st_mtime_ns)
    if key in _detay_onbellek:
        return _detay_onbellek[key]
    d = None
    if output.suffix.lower() == ".png":
        try:
            d = png_detay.read(output)
        except (OSError, ValueError):  # yarim/bozuk PNG: yan dosyaya dus
            d = None
    if d is None:
        yan_ = output.parent / f"{output.stem}.zincir.json"
        if yan_.exists():
            d = json.loads(yan_.read_text(encoding="utf-8"))
            if isinstance(d, dict) and "boyut" in d:
                d["boyut"] = pipeline_engine.legacy_saved_ratio(d["boyut"])
            return d  # yan dosya ayri degisebilir: onbellege alma
    if isinstance(d, dict) and "boyut" in d:
        d["boyut"] = pipeline_engine.legacy_saved_ratio(d["boyut"])
    if d is not None:
        _detay_onbellek[key] = d
    return d


def local_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("10.255.255.255", 1))  # paket gitmez, sadece hangi ag kartinin kullanilacagini sorar
        return s.getsockname()[0]


# bolme 4. adim: zincir_sira ve studio_server ikisi de kullanir
def relative_output_path(path):
    if path.is_relative_to(CIKTI):
        return path.relative_to(CIKTI).as_posix()
    return path.relative_to(ISLER).as_posix() if path.is_relative_to(ISLER) else path.relative_to(pipeline_engine.KOK).as_posix()  # kutuphane gorseli (Qwen sohbeti)


kut_ajan = {"durum": None, "canli": "", "adimlar": [], "oneriler": [], "sonuc": None, "hata": None, "iptal": False}


def estimate_edit_time(model):
    """Ayni modelle son 5 duzenlemenin ortanca suresi (detay dosyalarindan); hic yoksa None."""
    durations = []
    for p in sorted((CIKTI / "duzenle").glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True):
        d = read_output_metadata(p) or {}
        if d.get("model") == model and d.get("sure_sn"):
            durations.append(d["sure_sn"])
            if len(durations) == 5:
                break
    return sorted(durations)[len(durations) // 2] if durations else None


# Krea metinden gorsel sure olcumu (2026-12-06, 3:4, 8 adim, isinmis ComfyUI): (MP, toplam sn, ornekleme sn).
# 6 MP ustu VRAM tasar (8.29 MP: 75 sn/adim); comfyui-wan.md
KREA_MP_OLCUM = [(0.53, 20, 7), (1.03, 28, 16), (1.53, 38, 24), (1.95, 45, 28), (2.41, 54, 33), (3.05, 61, 41),
                 (3.62, 65, 48), (3.98, 72, 54), (4.92, 81, 66), (5.95, 99, 81), (8.29, 622, 598)]


def krea_t2i_mp(aspect_ratio, mp=None):
    """t2i_wf ile ayni piksel hesabi (mp verilirse oran boyuttan, kenar 64'un kati)."""
    w, h = pipeline_engine.krea_image_dimensions(aspect_ratio if aspect_ratio in pipeline_engine.BOYUTLAR else "3:4", mp)
    return w * h / 1e6


_krea_sure_onbellek = (0.0, [])


def _read_krea_timings():
    global _krea_sure_onbellek
    an, durations = _krea_sure_onbellek
    simdi = time.monotonic()
    if simdi - an < 60:
        return durations
    durations = []
    for file in sorted((CIKTI / "duzenle").glob("*.png"), reverse=True)[:100]:
        try:
            d = read_output_metadata(file)
            if not d or d.get("model") != "krea" or d.get("girdi_var") is not False or d.get("bolgesel"):
                continue
            sn = d.get("sure_sn")
            if isinstance(sn, (int, float)) and sn > 0:
                text = d.get("en")
                token = estimate_tokens(*count_characters(text)) if isinstance(text, str) else None
                durations.append((krea_t2i_mp(d.get("boyut"), d.get("mp")), d.get("adim") or 8, sn, token))
        except (OSError, ValueError, TypeError):
            continue
    _krea_sure_onbellek = simdi, durations
    return durations


def estimate_krea_image_time(aspect_ratio, mp=None, steps=None, token=None):
    """Benzer boyut, adim ve prompt uzunlugundaki olcumleri tercih eder."""
    m, o = krea_t2i_mp(aspect_ratio, mp), KREA_MP_OLCUM
    token = 128 if token is None else token
    durations = [sn for olcum_mp, olcum_adim, sn, olcum_token in _read_krea_timings()
               if olcum_adim == (steps or 8) and abs(olcum_mp - m) <= m * 0.10
               and olcum_token is not None and abs(olcum_token - token) <= max(32, token * 0.25)][:5]
    if len(durations) >= 3 or (m >= 6 and durations):
        return round(sorted(durations)[len(durations) // 2])
    i = next((k for k in range(1, len(o)) if m <= o[k][0]), len(o) - 1)
    (m0, t0, s0), (m1, t1, s1) = (o[0], o[1]) if m <= o[0][0] else (o[i - 1], o[i])
    f = (m - m0) / (m1 - m0)
    toplam, ornek = t0 + (t1 - t0) * f, s0 + (s1 - s0) * f
    return max(10, round(toplam - ornek + ornek * (steps or 8) / 8 * sampling_multiplier(token)))


# sahne ornek gorselleri: user/zincir_sahne/<no>.jpg (480 px); Senaryo kartlarinda gorunur, telefon ve PC ayni gorsun
SAHNE_GORSEL = pipeline_engine.KOK / "user" / "zincir_sahne"
SAHNE_NO = re.compile(r"\d{1,3}[a-z]?(?:-p\d?)?(?:-b)?(?:-e)?(?:-[gdsat])?(?:-k[cigop])?(?:-c[oyau])?(?:-w[1-3])?")
# sahne no + varyasyon: -p (POV), -pN (N. rol), -b (brutal), -e (kisi varyasyonu), -g/-d/-s/-a/-t (Marmaray zamani),
# -k kiyafet, -c kamera yonu, -w referans kisi secimi (senaryo-secenek.js)


SAHNE_KAYNAK = SAHNE_GORSEL / "kaynak.json"  # sahne anahtari -> onizlemenin output'taki dosyasi (galerideki begeni buradan okunur)
_sahne_kilit = threading.Lock()


def scene_sources():
    return json.loads(SAHNE_KAYNAK.read_text(encoding="utf-8")) if SAHNE_KAYNAK.exists() else {}


def save_scene_source(scene_number, path=None):
    with _sahne_kilit:
        k = scene_sources()
        if path:
            k[scene_number] = path
        elif k.pop(scene_number, None) is None:
            return
        SAHNE_KAYNAK.write_text(json.dumps(k, ensure_ascii=False, indent=1), encoding="utf-8")


def save_scene_image(scene_number, source):
    """kaynak: dosya yolu ya da dosya benzeri; 480 px JPEG olarak kaydeder. output'taki dosyaysa kaynagi hatirlanir."""
    SAHNE_GORSEL.mkdir(parents=True, exist_ok=True)
    im = ImageOps.exif_transpose(Image.open(source)).convert("RGB")
    im.thumbnail((480, 480))
    im.save(SAHNE_GORSEL / f"{scene_number}.jpg", "JPEG", quality=85)
    path = None
    if isinstance(source, Path) and source.resolve().is_relative_to(CIKTI):
        path = source.resolve().relative_to(CIKTI).as_posix()
    save_scene_source(scene_number, path)


def error_response(message, kod=400):
    return web.json_response({"hata": message}, status=kod)


def resolve_output_path(relative_output_path):
    """Galerideki bir ComfyUI ciktisi; output disina ve zincirin kendi dosyalarina cikamaz."""
    yol = (CIKTI / relative_output_path).resolve()
    if (not yol.is_relative_to(CIKTI) or any(yol.is_relative_to(z) for z in (*ZINCIR_CIKTILARI, COP)) or yol.suffix.lower() not in (CIKTI_UZANTI | {".mp3", ".flac", ".wav", ".ogg", ".opus", ".m4a", ".aac"})
            or not yol.is_file()):
        return None
    return yol


def resolve_source_video(source):
    """Galeriden gelen video: ComfyUI ciktisi (yol) ya da zincirin gosterilen surumu (is_ + dosya)."""
    if source.get("is_"):
        name, file = source["is_"], source.get("dosya", "")
        path = ISLER / name / file
        return path if IS_ADI.fullmatch(name) and file.endswith(".mp4") and "/" not in file and "\\" not in file and path.is_file() else None
    path = resolve_output_path(source.get("yol", ""))
    return path if path and path.suffix.lower() in (".mp4", ".webm") else None


PORT = 80  # telefondan http://dododo.local (port yazmadan); 2026-11-19 8765den geri alindi. PC disindan gelen parola girer (zincir_guvenlik.py)

"""
LoRA icin otomatik foto secimi (deneysel mod). Yuz kimlik kontrolu YOK (ilk surum).
Akis: klasor tara -> kopya ele (ayni ve yatay cevrilmis) -> yakin-kopya ele -> kadraj kotasina gore sec.
Qwen analizi ayri adim; bu modul sadece girdi olarak analiz sozlukleri alir:
  {"dosya": str, "kadraj": str, "kalite": int 0-100}
Kadraj degerleri: yakin_portre, omuz, bel_ustu, uc_ceyrek, tam_boy.
"""
from core.compatibility import legacy_parameters
from pathlib import Path

from PIL import Image, ImageOps

UZANTI = {".png", ".jpg", ".jpeg", ".webp"}
# GPT onerisi, 40 foto. Notlar: onden/uc ceyrek agirlikli; profil ayri etiketle, kota disi.
KOTA_VARSAYILAN = {"yakin_portre": 10, "omuz": 8, "bel_ustu": 10, "uc_ceyrek": 5, "tam_boy": 7}
# Kalibrasyon (karakter_v3, 2026-12): JPEG yeniden kaydetmede fark 0-1 bit; yari boyut + parlaklik degisiminde
# fark 70-129 bit (farkli fotolarin medyani 122) -> aHash yalnizca yeniden kaydetme/ayna kopyayi yakalar.
# Ayni pozdaki yakin kareler icin bu yetmez; o icin embedding gerekir (sonraki adim).
YAKIN_ESIK = 2  # 16x16 aHash'te en fazla bu kadar bit farki: ayni kare, sadece yeniden kaydedilmis


@legacy_parameters(boyut="size")
def ahash(im, size=16):
    """Ortalama hash: gri tonlama, kucultme, ortalamanin ustu=1. Renk/boyut degisse bile yakin kalir."""
    g = im.convert("L").resize((size, size), Image.BILINEAR)
    px = list(g.getdata())
    ort = sum(px) / len(px)
    bits = 0
    for i, v in enumerate(px):
        if v > ort:
            bits |= 1 << i
    return bits


def hamming_distance(a, b):
    return (a ^ b).bit_count()


def sharpness(im):
    """Kenar tepkisinin varyansi: bulanik foto dusuk, net foto yuksek. Ham deger; kalite icin normallestirilir."""
    from PIL import ImageFilter, ImageStat
    kenar = im.convert("L").filter(ImageFilter.FIND_EDGES)
    return ImageStat.Stat(kenar).var[0]


@legacy_parameters(klasor="folder")
def scan_photos(folder):
    """Klasordeki gorselleri ve hash'lerini cikarir. Yatay cevrilmis kopya ayni hash'i paylasir."""
    records = []
    for p in sorted(Path(folder).iterdir()):
        if not p.is_file() or p.suffix.lower() not in UZANTI:
            continue
        try:
            im = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
        except Exception:
            records.append({"dosya": p.name, "hata": "açılamadı"})
            continue
        h = ahash(im)
        ayna = ahash(ImageOps.mirror(im))
        records.append({"dosya": p.name, "hash": min(h, ayna), "boyut": im.size})
    return records


@legacy_parameters(kayitlar="records")
def remove_duplicates(records):
    """Yakin kopyalari eler; ayni kopya grubundan yalnizca ilkini tutar. Dondurur: (kalanlar, elenenler)."""
    kalan, elenen = [], []
    for k in records:
        if "hash" not in k:
            elenen.append({**k, "neden": "açılamadı"})
            continue
        kopya = next((t for t in kalan if hamming_distance(t["hash"], k["hash"]) <= YAKIN_ESIK), None)
        if kopya:
            elenen.append({**k, "neden": f"kopya: {kopya['dosya']}"})
        else:
            kalan.append(k)
    return kalan, elenen


def select_by_quota(analizler, kotalar=None):
    """Her kadraj kotasina en yuksek kaliteli fotolari alir; bos kalan slotlari genel kaliteyle doldurur.
    analizler: kopya elemeden gecmis kayitlar + {"kadraj", "kalite"} alanlari. Dondurur: (secilenler, eksik_kotalar)."""
    kotalar = dict(kotalar or KOTA_VARSAYILAN)
    adaylar = sorted(analizler, key=lambda a: a.get("kalite", 0), reverse=True)
    selected, kullanilan = [], set()
    eksik = {}
    for kadraj, target in kotalar.items():
        sayac = 0
        for a in adaylar:
            if sayac >= target:
                break
            if a["dosya"] in kullanilan or a.get("kadraj") != kadraj:
                continue
            selected.append({**a, "neden": f"kota: {kadraj}"})
            kullanilan.add(a["dosya"])
            sayac += 1
        if sayac < target:
            eksik[kadraj] = target - sayac
    toplam = sum(kotalar.values())
    for a in adaylar:
        if len(selected) >= toplam:
            break
        if a["dosya"] not in kullanilan:
            selected.append({**a, "neden": "genel kalite (kota eksiği)"})
            kullanilan.add(a["dosya"])
    return selected, eksik


KADRAJLAR = {"closeup": "yakin_portre", "close-up": "yakin_portre", "portrait": "yakin_portre", "selfie": "yakin_portre",
             "shoulder": "omuz", "chest": "omuz", "waist": "bel_ustu", "bust": "bel_ustu",
             "three-quarter": "uc_ceyrek", "knee": "uc_ceyrek", "full body": "tam_boy", "full": "tam_boy"}

# Qwen'e tek foto icin: sadece iki satir, kod ayristirir (kadraj ve 0-100 kalite)
ANALIZ_SISTEM = """Look at this photo of a person. Answer with exactly three lines and nothing else.
FACE: visible or not_visible (is the person's face clearly visible? back of head or face hidden = not_visible)
SHOT: choose ONE of: closeup_face (face and head fill the frame; only possible if FACE is visible), shoulders (head to shoulders/chest), waist_up (head to hips), knees_up (head to knees), full_body (whole body visible). Judge by how much of the body is visible.
QUALITY: a number from 0 to 100. 100 = sharp, natural, one clear person, no anatomy or collage errors; 50 = visible flaws; 0 = unusable. Use the full range, e.g. 37 or 83."""


@legacy_parameters(metin="text")
def parse_analysis(text):
    """Qwen cevabini {kadraj, kalite} sozlugune cevirir. Taninmayan kadraj 'bilinmiyor', kalite 0 olur."""
    kadraj, kalite, yuz = "bilinmiyor", 0, None
    for satir in (text or "").splitlines():
        # Qwen bazen "SHOT:" / "QUALITY:" onekini yazar, bazen sadece degeri: ikisini de kabul et
        deger = satir.split(":", 1)[1] if ":" in satir and satir.split(":", 1)[0].strip().upper() in ("SHOT", "QUALITY", "FACE") else satir
        deger = deger.strip().lower()
        if "not_visible" in deger or "not visible" in deger:
            yuz = False
        elif yuz is None and deger.startswith("visible"):
            yuz = True
        if kadraj == "bilinmiyor":
            for key, k in KADRAJLAR.items():
                if key in deger:
                    kadraj = k
                    break
        if kalite == 0:
            sayilar = "".join(ch for ch in deger if ch.isdigit() or ch == " ").split()
            if sayilar and sayilar[0].isdigit():
                kalite = max(0, min(100, int(sayilar[0])))
    # Yuz gorunmuyorsa "yakin portre" olamaz: Qwen'in celiskisini kod duzeltir
    if yuz is False and kadraj == "yakin_portre":
        kadraj = "bilinmiyor"
    return {"kadraj": kadraj, "kalite": kalite, "yuz": yuz}

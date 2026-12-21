"""
Zincirleme I2V: senaryo dosyasindaki her satir icin 5 sn'lik bir parca uretir,
her parca bir oncekinin son karesinden (kayipsiz PNG) baslar, sonda hepsini birlestirir.

Kullanim (ComfyUI venv python'u ile; renk esitleme icin numpy+Pillow gerekir):
  venv\\Scripts\\python.exe backend\\studio_cli.py scenario.txt
  ... studio_cli.py scenario.txt --kuru            # Print the plan without calling ComfyUI.
  ... studio_cli.py scenario.txt --renk 0          # Disable color matching.
  ... studio_cli.py scenario.txt --workflow api.json   # Load an API workflow file.

  ... studio_cli.py scenario.txt --cevirme         # Skip translation for English input.

Hareket satirlarini Turkce yazabilirsin: once hepsi yerel Qwen ile cevrilir, her birini sen onaylarsin,
cevirici kapanir (RAM geri verilir), sonra video uretimi baslar. Bekci calismiyorsa acilir.
Yarida kalirsa (bekci kapattiysa) ayni komutu tekrar calistir: biten parcalar ve onayli promptlar atlanir.
"""
from core.compatibility import legacy_parameters
import argparse
import copy
import glob
import hashlib
import io
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from lora.paths import LORALAR, lora_files
from generation import telemetry as uretim
from generation.model_files import model_name, registered_lora, resolve_workflow_models
from studio_paths import comfy_root
from studio_config import output_directory

sys.stdout.reconfigure(encoding="utf-8")

SUNUCU = "http://127.0.0.1:8188"
FPS = 16
# Wan 2.2 Q4'te megapiksel x parca saniyesi bunu gecince 16 GB VRAM paylasimli bellege tasiyor ve sampler neredeyse duruyor
# (0.38 MP x 5.5 sn ve 0.25 x 7 sn sorunsuz, 0.38 x 7 sn 6 GB tasti)
WAN_MP_SN = 2.1
SAVE_NODE_ID = "900"
ISTEMCI = uuid.uuid4().hex  # ComfyUI ara onizlemeleri bu kimlige websocket'ten yollar (studio_server dinler)
PROJE = Path(__file__).resolve().parents[2]  # Studio: kod, web dosyalari, .bat'lar
KOK = comfy_root(PROJE)  # ComfyUI koku: venv, models, input, output, user
OUTPUT = output_directory(KOK)

# "wan" workflow'u oldugu gibi kullanir. "acik" ayni workflow, LightX2V LoRA'lari sansursuz cifte (rzgar n54vv) degisir.
MODELLER = {
    "wan": None,
    "acik": {"lora": {"high": "Wan2.2_LightX2V_high_n54vv.safetensors", "low": "Wan2.2_LightX2V_low_n54vv.safetensors"}},
    "h3": None,  # MiniMax H3 10Eros v1 int8 (2026-12-07 geri geldi): ayri yol, zincir_h3.py; LoRA/SVI/anahtar kare yok
}
H3_FPS = 24  # MiniMax H3 24 fps (2026-11-04 kaldirilmisti, 2026-12-07 zincir_h3.py ile geri)
SES_NODE_ID = "901"
BITIS_NODE_ID = "902"
# decode oncesi latent kaydi: GPU VAE'de cokerse yeniden baslatmada sampling atlanir, sadece decode calisir
LATENT_NODE_ID = "903"
LATENT_YUKLE_ID = "904"
# HIGH sonrasi latent kaydi: LOW sampler'da cokerse yeniden baslatmada HIGH atlanir, LOW bu latent'ten devam eder
LATENT_HIGH_ID = "905"
LATENT_HIGH_YUKLE_ID = "906"


def model_fps(model):
    return H3_FPS if model == "h3" else FPS


# ---------- senaryo ----------

def read_scenario(path):
    sabit, duration, image, lines = None, None, None, {}
    for raw in Path(path).read_text(encoding="utf-8-sig").splitlines():
        s = raw.strip()
        if not s or s.startswith("#") or ":" not in s:
            continue
        key, value = (x.strip() for x in s.split(":", 1))
        ust = key.upper()
        if ust == "SABIT":
            sabit = value
        elif ust == "SURE":
            duration = float(value)
        elif ust == "GORSEL":
            image = value
        elif key.isdigit():
            lines[int(key)] = value
    if not lines:
        sys.exit("Senaryoda '1: ...' gibi hareket satiri yok.")
    return sabit, duration, image, lines


def segment_actions(lines, count):
    """Her parca icin hareket metni. '=' bir oncekini tekrarlar, eksik satirlar sonuncuyu tekrarlar."""
    result, previous = [], None
    for i in range(1, count + 1):
        text = lines.get(i)
        if text is None or text.startswith("="):
            text = previous
        if text is None:
            sys.exit(f"{i}. parcanin hareketi yok (ilk satir '=' olamaz).")
        result.append(text)
        previous = text
    return result


# ---------- ceviri + onay ----------

def approve_prompts(actions, folder):
    """Her farkli satiri cevirir, kullaniciya onaylatir. Sonuc: parca sirasiyla Ingilizce promptlar."""
    record_data = folder / "promptlar.json"
    if record_data.exists():
        previous = json.loads(record_data.read_text(encoding="utf-8"))
        if previous.get("tr") == actions:
            print("Onayli promptlar kayittan alindi (promptlar.json).")
            return previous["en"]

    sys.path.insert(0, str(PROJE / "comfy_nodes" / "prompt_translation"))
    from translator import PromptTranslator, cache_translation

    print("\nCevirici aciliyor (islemcide, ilk ceviri ~30-60 sn)...")
    onayli = {}
    with PromptTranslator(log=lambda m: print(m) if "aciliyor" in m else None) as c:
        unique = list(dict.fromkeys(actions))
        for no, tr in enumerate(unique, 1):
            source, en = tr, c.translate(tr)
            while True:
                print(f"\n({no}/{len(unique)}) TR: {source}\n        EN: {en}")
                s = input("[E]vet (Enter)  [T]ekrar dene  [Y]eniden yaz  [I]ngilizce elle yaz  [V]azgec > ").strip(" ﻿").lower()[:1]
                if s in ("", "e"):
                    break
                if s == "t":
                    en = c.translate(source, yenile=True)
                elif s == "y":
                    yeni = input("Yeni metin (Turkce): ").strip()
                    if yeni:
                        source, en = yeni, c.translate(yeni)
                elif s in ("i", "ı"):
                    yeni = input("Ingilizce prompt: ").strip()
                    if yeni:
                        en = yeni
                elif s == "v":
                    sys.exit("Vazgecildi, video uretilmedi.")
            cache_translation(tr, en)  # ComfyUI'daki Prompt Cevir dugumu de bu metin icin ayni prompti kullanir
            onayli[tr] = en
    print("\nCevirici kapatildi, RAM geri verildi.")

    result = [onayli[h] for h in actions]
    record_data.write_text(json.dumps({"tr": actions, "en": result}, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


def start_watchdog_process():
    from studio_processes import start_watchdog
    start_watchdog(KOK)


def notify_phone(title, message, address=None):
    """ntfy ile telefona bildirim; kanal user\\ntfy_konu.txt'de (bekci de ayni kanali kullanir). adres: tiklayinca / Ac ile acilir. Gitmezse is etkilenmez."""
    path = KOK / "user" / "ntfy_konu.txt"
    if not path.exists():
        return
    m = {"topic": path.read_text().strip(), "title": title, "message": message, "priority": 3}  # 4 telefonu uzun titretiyordu
    if address:
        m.update(click=address, actions=[{"action": "view", "label": "Aç", "url": address}])
    try:
        urllib.request.urlopen(urllib.request.Request("https://ntfy.sh", data=json.dumps(m).encode(),
                                                      headers={"Content-Type": "application/json"}), timeout=5).close()
    except OSError as e:
        print(f"Telefona bildirim gonderilemedi: {e}")


# ---------- ComfyUI API ----------

@legacy_parameters(yol="path")
def request(path, data=None, titles=None):
    req = urllib.request.Request(SUNUCU + path, data=data, headers=titles or {})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def request_json(path, object_name=None):
    data = None if object_name is None else json.dumps(object_name).encode()
    return json.loads(request(path, data, {"Content-Type": "application/json"} if data else None))


LIB = KOK / "input" / "zincir" / "lib"  # gorsel kutuphanesi: icerik hash'i adli tek kopya
KUTUPHANE = KOK / "user" / "zincir_kutuphane.json"  # hash -> {ad, kaynak, etiket, sayi, son, eklendi, boyut, gizli?}
GIRDI_ALIAS = KOK / "user" / "zincir_girdi_alias.json"  # eski is adi (duzenle_<ts>.png) -> hash
_KUT_KILIT = threading.RLock()


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_json(path, data):
    gecici = path.with_name(path.name + ".tmp")
    gecici.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(gecici, path)


@legacy_parameters(bas="start")
def delete_legacy_library_entry(time_limit, start=0):
    """Kutuphanede sinir_sn'den uzun suredir kullanilmayan gorseller (girdi ve uretilen) dosyasiyla silinir (2026-11-25:
    ciktilarla ayni sure). Sure son kullanimdan (yoksa eklenmeden) sayilir; bas: ozelligin acildigi an, oncesi sayilmaz.
    Kayitsiz (sahipsiz) png'ler de dosya yasina gore gider. Siradaki isler gorsellerini ayri tuttugu icin etkilenmez. Silinen sayisi."""
    simdi, silinen = time.time(), 0
    with _KUT_KILIT:
        k = read_json(KUTUPHANE)
        for id_, e in list(k.items()):
            if isinstance(e, dict) and simdi - max(e.get("son") or e.get("eklendi") or 0, start) > time_limit:
                (LIB / f"{id_}.png").unlink(missing_ok=True)
                del k[id_]
                silinen += 1
        if silinen:
            write_json(KUTUPHANE, k)
        for p in LIB.glob("*.png") if LIB.is_dir() else []:
            if p.stem not in k and simdi - max(p.stat().st_mtime, start) > time_limit:
                p.unlink(missing_ok=True)
                silinen += 1
    return silinen


def link_library_file(file):
    """dosya'yi kutuphanedeki ayni icerikli gorsele hardlink yapar: diskte ikinci kopya olmaz. Kutuphanede yoksa dokunmaz."""
    file = Path(file)
    source = LIB / f"{hashlib.sha1(file.read_bytes()).hexdigest()}.png"
    if not source.is_file() or os.path.samefile(source, file):
        return
    gecici = file.with_name(file.name + ".bag")
    try:
        os.link(source, gecici)
        os.replace(gecici, file)
    except OSError:
        gecici.unlink(missing_ok=True)


# Bitmis videolar tek yerde: output/videolar/<is>[_72fps|_sesN|_2x].mp4, is ayrintilari mp4'un comment metadata'sinda (JSON).
# Is klasorundeki ayni ad bu dosyaya hardlink: tek kopya, galeri/devam/ses eskisi gibi is klasorunden calisir.
VIDEOLAR = OUTPUT / "videolar"


def publish_video(folder):
    folder = Path(folder)
    name = folder.name
    try:
        info = json.loads((folder / "is.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    start = folder / "baslangic.png"
    if start.exists():  # baslangic gorseli kopyalanmaz; kutuphanedeki asil dosyanin yolu yazilir
        asil = LIB / f"{hashlib.sha1(start.read_bytes()).hexdigest()}.png"
        info["baslangic"] = str(asil if asil.is_file() else start)
    info["is"], info["is_klasoru"] = name, str(folder)
    title = (info.get("parcalar") or [{}])[0].get("en", "")[:200]
    for v in sorted(folder.glob(f"{name}*.mp4")):
        if not re.fullmatch(rf"{name}(_\d+fps|_ses\d+)?(_2x)?\.mp4", v.name) or time.time() - v.stat().st_mtime < 60:
            continue
        target = VIDEOLAR / v.name
        if target.exists() and os.path.samefile(target, v):
            continue
        VIDEOLAR.mkdir(parents=True, exist_ok=True)
        gecici = target.with_name(target.stem + ".tmp.mp4")
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(v), "-map", "0", "-c", "copy", "-movflags", "+faststart",
                            "-metadata", f"title={title}", "-metadata", f"comment={json.dumps(info, ensure_ascii=False)}", str(gecici)])
        if r.returncode or not gecici.exists():
            gecici.unlink(missing_ok=True)
            continue
        mtime = v.stat().st_mtime
        os.replace(gecici, target)
        os.utime(target, (mtime, mtime))  # galeri siralamasi bozulmasin
        bag = v.with_name(v.name + ".bag")
        try:
            os.link(target, bag)
            os.replace(bag, v)
        except OSError:
            bag.unlink(missing_ok=True)


def publish_videos():
    """Yayinlanmamis bitmis videolari olan tum isleri output/videolar'a alir; is bitislerinde arka planda cagrilir."""
    for k in sorted((KOK / "zincir_isler").iterdir()):
        if k.is_dir() and (k / f"{k.name}.mp4").exists():
            try:
                publish_video(k)
            except OSError:
                pass


@legacy_parameters(kaynak="source", ad="name", yol="path", zaman="timestamp")
def add_to_library(image_bytes=None, source="girdi", name="", path=None, kullan=True, timestamp=None, alias=None):
    """Gorseli kutuphaneye koyar (ayni icerik ikinci kez yazilmaz), hash'i dondurur. yol verilirse dosya hardlink'le alinir.
    kaynak: "girdi" (kullanicinin sectigi) ya da "uretilen" (zincir karesi, buyut girdisi...). Listeden cikarilmis gorsel
    kullanicinin sectigi bir girdi olarak geri gelirse yeniden gorunur."""
    if image_bytes is None:
        image_bytes = path.read_bytes()
    ozet = hashlib.sha1(image_bytes).hexdigest()
    target = LIB / f"{ozet}.png"
    simdi = timestamp or time.time()
    with _KUT_KILIT:
        LIB.mkdir(parents=True, exist_ok=True)
        if not target.is_file():
            try:
                if not path:
                    raise OSError
                os.link(path, target)
            except OSError:
                gecici = target.with_name(target.name + ".tmp")
                gecici.write_bytes(image_bytes)
                os.replace(gecici, target)
        k = read_json(KUTUPHANE)
        e = k.get(ozet)
        if not e:
            try:
                from PIL import Image
                size = list(Image.open(io.BytesIO(image_bytes)).size)
            except Exception:
                size = None
            e = k[ozet] = {"ad": name, "kaynak": source, "etiket": [], "sayi": 0, "eklendi": simdi, "son": simdi, "boyut": size}
        if source == "girdi":
            e["kaynak"] = "girdi"
            e.pop("gizli", None)
        if name and not e.get("ad"):
            e["ad"] = name
        if kullan:
            e["sayi"] = e.get("sayi", 0) + 1
            e["son"] = max(e.get("son", 0), simdi)
        write_json(KUTUPHANE, k)
        if alias:
            a = read_json(GIRDI_ALIAS)
            a[alias] = ozet
            write_json(GIRDI_ALIAS, a)
    return ozet


def upload_image_file(image_bytes, name, library=None):
    """kutuphane verilirse ("girdi"/"uretilen") gorsel her is icin yeni ad acmaz: input/zincir/lib/<hash>.png tek kopya,
    eski ad takma ad tablosuna yazilir (Tekrar, girdi gosterme oradan bulur). ComfyUI input klasorunu dogrudan okur."""
    if library:
        return f"zincir/lib/{add_to_library(image_bytes, library, alias=name)}.png"
    sinir = uuid.uuid4().hex
    govde = io.BytesIO()
    for alan, value in (("overwrite", "true"), ("type", "input"), ("subfolder", "zincir")):
        govde.write(f'--{sinir}\r\nContent-Disposition: form-data; name="{alan}"\r\n\r\n{value}\r\n'.encode())
    govde.write(f'--{sinir}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\n'
                f"Content-Type: image/png\r\n\r\n".encode())
    govde.write(image_bytes)
    govde.write(f"\r\n--{sinir}--\r\n".encode())
    response = json.loads(request("/upload/image", govde.getvalue(),
                             {"Content-Type": f"multipart/form-data; boundary={sinir}"}))
    _deduplicate_input(image_bytes, KOK / "input" / response.get("subfolder", "") / response["name"])
    return f"{response['subfolder']}/{response['name']}" if response.get("subfolder") else response["name"]


_TEKIL_KILIT = threading.Lock()
_TEKIL_DOSYA = KOK / "user" / "zincir_girdi_hash.json"


@legacy_parameters(yol="path")
def _deduplicate_input(image_bytes, path):
    """Ayni icerikli girdi gorseli ikinci kez disk yer kaplamasin: yukleme sonrasi, ayni icerik onceden varsa yeni dosya
    onun sabit baglantisi (hardlink) olur. Dosya adlari ve tek tek silme aynen calisir; hata olursa dosya oldugu gibi kalir."""
    try:
        ozet = hashlib.sha1(image_bytes).hexdigest()
        with _TEKIL_KILIT:
            try:
                indeks = json.loads(_TEKIL_DOSYA.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                indeks = {}
            asil = KOK / "input" / indeks[ozet] if ozet in indeks else None
            if asil and asil != path and asil.is_file() and not os.path.samefile(asil, path):
                gecici = path.with_name(path.name + ".tekil")
                os.link(asil, gecici)
                os.replace(gecici, path)
            elif not asil or not asil.is_file():
                indeks[ozet] = path.relative_to(KOK / "input").as_posix()
                _TEKIL_DOSYA.write_text(json.dumps(indeks), encoding="utf-8")
    except (OSError, ValueError):
        pass


def download_file(metadata):
    q = urllib.parse.urlencode({"filename": metadata["filename"], "subfolder": metadata.get("subfolder", ""),
                                "type": metadata.get("type", "output")})
    return request(f"/view?{q}")


ARAYUZ_ALANLARI = {"control_after_generate", "upload"}  # arayuzde widget, API'de input degil
BILINEN_WIDGETLAR = {"PromptCevir": ["aktif"]}
ATLANAN_TIPLER = {"Note", "MarkdownNote"}


def convert_workflow_to_api(ui):
    """Kaydedilmis (arayuz) workflow json'unu API formatina cevirir."""
    linkler = {l[0]: l for l in ui["links"]}
    api = {}
    for n in ui["nodes"]:
        if n["type"] in ATLANAN_TIPLER or n.get("mode", 0) != 0:
            continue
        names = list((n.get("widgets_values_named") or {}).keys()) or BILINEN_WIDGETLAR.get(n["type"], [])
        values = n.get("widgets_values") or []
        if isinstance(values, dict):
            girdiler = dict(values)
        elif len(names) == len(values):
            girdiler = dict(zip(names, values))  # deger guncel liste, ad kayittan
        elif not values:
            girdiler = {}
        else:
            sys.exit(f"Workflow dosyasi cevrilemedi: dugum {n['id']} ({n['type']}) ayar adlari bilinmiyor.")
        girdiler = {k: v for k, v in girdiler.items() if k not in ARAYUZ_ALANLARI}
        for g in n.get("inputs", []):
            if g.get("link") is not None:
                l = linkler[g["link"]]
                girdiler[g["name"]] = [str(l[1]), l[2]]
        api[str(n["id"])] = {"class_type": n["type"], "inputs": girdiler, "_meta": {"title": n.get("title") or n["type"]}}
    return api


def read_workflow_file(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return convert_workflow_to_api(data) if "nodes" in data else data


def load_saved_i2v_workflow():
    folder = KOK / "user" / "default" / "workflows"
    adaylar = sorted(folder.glob("Wan 2.2 14B GGUF - Image to Video*.json"), key=lambda p: p.stat().st_mtime)
    if not adaylar:
        sys.exit("ComfyUI gecmisi bos ve kayitli I2V workflow'u bulunamadi. --workflow ile dosya ver.")
    print(f"ComfyUI gecmisi bos, workflow dosyadan okunuyor: {adaylar[-1].name}")
    return convert_workflow_to_api(json.loads(adaylar[-1].read_text(encoding="utf-8")))


def load_workflow_from_history():
    gecmis = request_json("/history?max_items=50")
    adaylar = []
    for kayit in gecmis.values():
        prompt = kayit["prompt"][2]
        if not any(n.get("class_type") == "WanImageToVideo" for n in prompt.values()):
            continue
        # zincirin kendi gonderdigi parcalar taban olmaz: ek LoRA'lari ve model degisikligi icinde gelir, ustune yenisi eklenince dongu olusur
        if prompt.get(SAVE_NODE_ID, {}).get("_meta", {}).get("title") == "zincir kareler":
            continue
        timestamp = next((m[1].get("timestamp", 0) for m in kayit.get("status", {}).get("messages", [])
                      if m[0] == "execution_start"), 0)
        adaylar.append((timestamp, prompt))
    if not adaylar:  # ComfyUI yeniden acilinca gecmis sifirlanir
        return load_saved_i2v_workflow()
    return max(adaylar, key=lambda a: a[0])[1]


def submit_and_wait(prompt, stage=None):
    token = uretim.start_tracking(prompt, stage)
    try:
        return _submit_and_wait(prompt, token)
    finally:
        uretim.finish_tracking(token)


def _submit_and_wait(prompt, token):
    prompt = resolve_workflow_models(prompt)
    dosyalar = lora_files()
    registered = {}

    @legacy_parameters(ad="name")
    def lora_name(name):
        if name in dosyalar:
            return str(dosyalar[name].relative_to(LORALAR))
        return registered_lora(name, SUNUCU, registered) or name

    prompt = {
        key: {**node, "inputs": {**node["inputs"],
                                "lora_name": lora_name(ad)}}
        if isinstance(ad := node.get("inputs", {}).get("lora_name"), str)
        else node
        for key, node in prompt.items()
    }
    response = request_json("/prompt", {"prompt": prompt, "client_id": ISTEMCI, "extra_data": {"preview_method": "auto"}})
    if response.get("node_errors"):
        sys.exit(f"ComfyUI workflow'u reddetti: {json.dumps(response['node_errors'], ensure_ascii=False)}")
    pid, start = response["prompt_id"], time.time()
    uretim.attach_prompt(token, pid)
    while True:
        time.sleep(5)
        try:
            record_data = request_json(f"/history/{pid}").get(pid)
        except OSError:  # URLError/ConnectionError: ComfyUI is ortasinda kapandi (bekci kesti ya da coktu); planli restartlar is arasinda olur
            sys.exit("ÇÖKME: ComfyUI iş sırasında kapandı (bekçi RAM limitinde kesti ya da çöktü). Ayrıntı: user/crashlog")
        if record_data:
            status = record_data.get("status", {})
            if status.get("status_str") == "error":
                sys.exit(f"Parca hata verdi: {json.dumps(status.get('messages', [])[-1:], ensure_ascii=False)}")
            if status.get("completed", True):
                print("\r" + " " * 40 + "\r", end="")
                return record_data["outputs"]
        print(f"\r   bekleniyor... {int(time.time() - start)} sn", end="", flush=True)


# ---------- workflow duzenleme ----------

def find_node(wf, class_name, title_contains=None, condition=None):
    for nid, n in wf.items():
        if n.get("class_type") != class_name:
            continue
        if title_contains and title_contains.lower() not in n.get("_meta", {}).get("title", "").lower():
            continue
        if condition and not condition(n):
            continue
        return nid
    return None


def replace_lora(wf, loras):
    """Workflow'daki HIGH/LOW LoRA'larini, adlarindaki high/low'a gore verilenlerle degistirir."""
    dugumler = [n for n in wf.values() if n["class_type"] == "LoraLoaderModelOnly"]
    if not dugumler:
        sys.exit("Workflow'da LoRA yukleyici bulunamadi.")
    for n in dugumler:
        n["inputs"]["lora_name"] = loras["high" if "high" in n["inputs"]["lora_name"].lower() else "low"]
        n["inputs"]["strength_model"] = 1


def add_lora(wf, loras):
    """Ek LoRA'lari ({high, low, guc}) HIGH ve LOW ornekleyicilerin modeline zincirler; eksik asama atlanir."""
    for asama, gurultu in (("high", "enable"), ("low", "disable")):
        ks = find_node(wf, "KSamplerAdvanced", condition=lambda n: n["inputs"].get("add_noise") == gurultu)
        for lora in (x for x in loras if x.get(asama)):
            i = 0
            while f"ek_lora_{asama}_{i}" in wf:  # ikinci cagri (SVI LoRA'si) ayni kimligi alirsa dugum kendine baglanir
                i += 1
            nid = f"ek_lora_{asama}_{i}"
            wf[nid] = {"class_type": "LoraLoaderModelOnly",
                       "inputs": {"model": wf[ks]["inputs"]["model"], "lora_name": lora[asama], "strength_model": lora["guc"]}}
            wf[ks]["inputs"]["model"] = [nid, 0]


KALITE_EK = "4K UHD, sharp focus, highly detailed, crisp textures."  # her Wan parca promptunun sonuna; "" ile kapanir

# ---------- SVI 2.0 Pro devam (2026-11-17, svi_test.py: 5 klipte son kare Laplace 36, PNG devaminda 8; sure ayni) ----------
# anchor = zincirin ilk karesi (her parcada ayni), prev = onceki parcanin LOW sonrasi latent'i; PNG'ye donulmez.
# Cikan videonun ilk karesi anchor'in kopyasi, 1-4. kareler onceki parcanin son latent'inin tekrari: birlestirirken SVI_ATILAN kare atilir.
SVI_LORA = {"high": "SVI_v2_PRO_Wan2.2-I2V-A14B_HIGH_lora_rank_128_fp16.safetensors",
            "low": "SVI_v2_PRO_Wan2.2-I2V-A14B_LOW_lora_rank_128_fp16.safetensors", "guc": 1.0}
SVI_ATILAN = 5
SVI_ENC_ID, SVI_OLCEK_ID, SVI_PREV_ID = "910", "911", "912"


def prepare_svi():
    return all((KOK / "models" / "loras" / SVI_LORA[k]).exists() for k in ("high", "low"))


def latent_dimensions(path):
    """kayitli latent'in (safetensors) [B, C, T, H, W] boyutu; okunamazsa None."""
    try:
        data = Path(path).read_bytes()
        start = int.from_bytes(data[:8], "little")
        baslik = json.loads(data[8:8 + start])
        # SaveLatent yaninda "latent_format_version_0" (shape [0]) da yazar; video latent'i 5 boyutlu olan
        return next(v["shape"] for k, v in baslik.items() if k != "__metadata__" and len(v.get("shape", [])) == 5)
    except (ValueError, KeyError, StopIteration, OSError):
        return None


def apply_svi(wf, previous_name=None, previous_size=None):
    """WanImageToVideo'yu WanImageToVideoSVIPro'ya cevirir: baslangic gorseli (anchor) VAE ile latent'e, prev_ad (input/ kokunde .latent)
    onceki parcanin latent'i. prev_boyut verilirse anchor tam o boyuta kirpilir (latent boyutlari tutmazsa dugum hata verir)."""
    wan_id = find_node(wf, "WanImageToVideo")
    wan = wf[wan_id]["inputs"]
    goruntu = wan["start_image"]
    if previous_size:
        wf[SVI_OLCEK_ID] = {"class_type": "ImageScale", "inputs": {"image": goruntu, "upscale_method": "lanczos",
                                                                   "width": previous_size[-1] * 8, "height": previous_size[-2] * 8, "crop": "center"}}
        goruntu = [SVI_OLCEK_ID, 0]
    wf[SVI_ENC_ID] = {"class_type": "VAEEncode", "inputs": {"pixels": goruntu, "vae": wan["vae"]}}
    yeni = {"positive": wan["positive"], "negative": wan["negative"], "length": wan["length"],
            "anchor_samples": [SVI_ENC_ID, 0], "motion_latent_count": 1}
    if previous_name:
        wf[SVI_PREV_ID] = {"class_type": "LoadLatent", "inputs": {"latent": previous_name}}
        yeni["prev_samples"] = [SVI_PREV_ID, 0]
    wf[wan_id] = {"class_type": "WanImageToVideoSVIPro", "inputs": yeni, "_meta": {"title": "SVI devam"}}
    add_lora(wf, [SVI_LORA])


def prepare_workflow(base, action, fixed_prompt, image_name, segment_seconds, seed, prefix, model="wan", mp=None, extra_loras=None, last_frame_name=None, svi=None):
    """mp: goruntu boyutu (megapiksel); None ise workflow'daki.
    son_adi: video bu kareyle biter; gorsel_adi None ise sadece bitis karesiyle (videonun oncesi).
    svi: None = eski yol; {"prev": input/ kokundeki .latent adi ya da None, "boyut": prev latent boyutu} = SVI devam (gorsel_adi anchor)."""
    wf = copy.deepcopy(base)
    olcek = find_node(wf, "ImageScaleToTotalPixels")
    if olcek:
        mp = mp or wf[olcek]["inputs"]["megapixels"]
        wf[olcek]["inputs"]["megapixels"] = min(mp, WAN_MP_SN / segment_seconds)
    m = MODELLER[model]
    if m:
        replace_lora(wf, m["lora"])
    if extra_loras:
        add_lora(wf, extra_loras)
    if KALITE_EK and KALITE_EK not in action:  # 2026-11-17: devamlarda netlik kaybina karsi deneme
        action = f"{action.rstrip()} {KALITE_EK}"
    hareket_id = find_node(wf, "PrimitiveStringMultiline", "HAREKET")
    sabit_id = find_node(wf, "PrimitiveStringMultiline", "SABIT")
    if hareket_id:
        wf[hareket_id]["inputs"]["value"] = action
        if fixed_prompt and sabit_id:
            wf[sabit_id]["inputs"]["value"] = fixed_prompt
    else:
        # Kutusuz eski workflow: pozitif CLIPTextEncode'a dogrudan yaz
        poz = find_node(wf, "CLIPTextEncode", "poz") or sys.exit("HAREKET kutusu / pozitif prompt bulunamadi.")
        wf[poz]["inputs"]["text"] = f"{action} {fixed_prompt or ''}".strip()

    # Ceviriyi zincir zaten yapti; workflow'da Prompt Cevir dugumu varsa tekrar cevirmesin
    for n in wf.values():
        if n.get("class_type") == "PromptCevir":
            n["inputs"]["aktif"] = False

    wf[find_node(wf, "LoadImage")]["inputs"]["image"] = image_name or last_frame_name  # boyut baslangic yoksa bitis karesinden

    frame = max(1, int(round(segment_seconds * 4))) * 4 + 1
    sure_id = find_node(wf, "PrimitiveFloat", "SURE")
    if sure_id:
        wf[sure_id]["inputs"]["value"] = segment_seconds
    wan_id = find_node(wf, "WanImageToVideo")
    wan = wf[wan_id]["inputs"]
    if last_frame_name:
        wf[wan_id]["class_type"] = "WanFirstLastFrameToVideo"
        wf[BITIS_NODE_ID] = {"class_type": "LoadImage", "inputs": {"image": last_frame_name}}
        wan["end_image"] = [BITIS_NODE_ID, 0]
        if not image_name:
            del wan["start_image"]
    if not isinstance(wan.get("length"), list):  # SURE kutusu bagli degilse kare sayisini dogrudan yaz
        wan["length"] = frame
    if svi is not None and not last_frame_name:
        apply_svi(wf, svi.get("prev"), svi.get("boyut"))

    ks = find_node(wf, "KSamplerAdvanced", condition=lambda n: n["inputs"].get("add_noise") == "enable")
    if ks:
        wf[ks]["inputs"]["noise_seed"] = seed
        if low_sampler(wf, ks):
            ust, name = prefix.rsplit("/", 1)
            wf[LATENT_HIGH_ID] = {"class_type": "SaveLatent", "inputs": {"samples": [ks, 0], "filename_prefix": f"latents/zincir/{ust}/high/{name}"}}

    sv =find_node(wf, "SaveVideo")
    if sv:
        wf[sv]["inputs"]["filename_prefix"] = f"video/zincir/{prefix}"

    decode = find_node(wf, "VAEDecode") or sys.exit("VAEDecode bulunamadi.")
    wf[SAVE_NODE_ID] = {"class_type": "SaveImage", "_meta": {"title": "zincir kareler"},
                        "inputs": {"images": [decode, 0], "filename_prefix": f"zincir/{prefix}/f"}}
    # cikti dugumu oldugu icin ComfyUI bunu decode'dan once calistirir (ux_friendly_pick_node)
    wf[LATENT_NODE_ID] = {"class_type": "SaveLatent", "inputs": {"samples": wf[decode]["inputs"]["samples"],
                                                                 "filename_prefix": f"latents/zincir/{prefix}"}}
    return wf, frame


def low_sampler(wf, ks):
    """HIGH sampler'in (ks) ciktisini alan LOW KSamplerAdvanced; tek sampler'li workflow'da None."""
    return find_node(wf, "KSamplerAdvanced", condition=lambda n: n["inputs"].get("latent_image") == [ks, 0])


def saved_latent(work, i, alt=""):
    """Bitmemis parcanin kaydedilmis latent'i (en yenisi; alt="high": HIGH sonrasi, bos: decode oncesi); yazilirken cokup yarim kaldiysa None."""
    adaylar = sorted((OUTPUT / "latents" / "zincir" / work / alt).glob(f"p{i:02d}_*.latent"), key=lambda p: p.stat().st_mtime)
    if not adaylar:
        return None
    data = adaylar[-1].read_bytes()
    # safetensors: 8 bayt baslik uzunlugu + json baslik + tensorler; kesik dosyada boyut tutmaz
    try:
        start = int.from_bytes(data[:8], "little")
        baslik = json.loads(data[8:8 + start])
        last = max(v["data_offsets"][1] for k, v in baslik.items() if k != "__metadata__")
    except (ValueError, KeyError):
        return None
    return adaylar[-1] if len(data) >= 8 + start + last else None


def resume_from_latent(wf, latent, node, upload_id, outputs):
    """dugum'un latent girisini kayitli latent'e (LoadLatent) baglar; ciktilara gerekmeyen dugumleri (onceki sampling) atar.
    Decode oncesi latent: dugum=VAEDecode, sadece kareler. HIGH latent: dugum=LOW sampler, kareler + decode oncesi kayit."""
    name = "zincir_" + "_".join(latent.relative_to(OUTPUT / "latents" / "zincir").with_suffix("").parts) + ".latent"
    shutil.copyfile(latent, KOK / "input" / name)  # LoadLatent sadece input/ kokunu listeler
    giris = "samples" if wf[node]["class_type"] == "VAEDecode" else "latent_image"
    wf[node]["inputs"][giris] = [upload_id, 0]
    wf[upload_id] = {"class_type": "LoadLatent", "inputs": {"latent": name}}
    gerekli, queue = set(), list(outputs)
    while queue:
        nid = queue.pop()
        if nid in gerekli:
            continue
        gerekli.add(nid)
        queue += [v[0] for v in wf[nid]["inputs"].values() if isinstance(v, list) and len(v) == 2 and v[0] in wf]
    return {k: v for k, v in wf.items() if k in gerekli}


# ---------- renk esitleme ----------

def match_colors(image_bytes, reference_bytes, strength):
    import numpy as np
    from PIL import Image
    frame = np.asarray(Image.open(io.BytesIO(image_bytes)).convert("RGB")).astype(np.float32)
    ref = np.asarray(Image.open(io.BytesIO(reference_bytes)).convert("RGB")).astype(np.float32)
    km, ks = frame.mean((0, 1)), frame.std((0, 1)) + 1e-6
    rm, rs = ref.mean((0, 1)), ref.std((0, 1))
    eslesen = (frame - km) / ks * rs + rm
    result = np.clip(frame + (eslesen - frame) * strength, 0, 255).astype(np.uint8)
    output = io.BytesIO()
    Image.fromarray(result).save(output, "PNG")
    return output.getvalue()


# ---------- netlik esitleme ----------
# Wan gecis karesini VAE ile yeniden cizerken her birlesimde netlik ~%20-30 duser (223552 olcumu:
# p01 son 147 -> p02 ilk 105 -> p03 81 -> p04 67, Laplace varyansi), parca icinde sabit kalir.
# Gecis karesini yuklemeden once unsharp ile ilk karenin netligi / NETLIK_KAYIP'a kadar keskinlestiririz.
NETLIK_KAYIP = 0.75   # bir birlesimde Laplace varyansinin kalan orani (olculen 0.71-0.82)
NETLIK_MAX_YUZDE = 150  # unsharp ust siniri (hale riski); 223552'de en kotu durum %78 gerekti

def laplacian_variance(image_bytes):
    import numpy as np
    from PIL import Image
    g = np.asarray(Image.open(io.BytesIO(image_bytes)).convert("L")).astype(np.float32)
    lap = -4 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:]
    return float(lap.var())


def match_sharpness(image_bytes, reference_bytes, strength, log=print):
    """Kareyi referansin netligine (kaybi telafi edecek kadar fazlasina) cekecek en kucuk unsharp'i uygular.
    guc 0-1: hedefe ne kadar yaklasilacagi. Zaten yeterince netse dokunmaz."""
    from PIL import Image, ImageFilter
    simdi = laplacian_variance(image_bytes)
    target = simdi + (laplacian_variance(reference_bytes) / NETLIK_KAYIP - simdi) * strength
    if simdi >= target:
        log(f"   netlik {simdi:.0f}, hedef {target:.0f}: dokunulmadi")
        return image_bytes
    kare = Image.open(io.BytesIO(image_bytes)).convert("RGB")

    def sharpening_score(percent):
        output = io.BytesIO()
        kare.filter(ImageFilter.UnsharpMask(radius=1.2, percent=percent, threshold=2)).save(output, "PNG")
        return output.getvalue()

    alt, ust = 1, NETLIK_MAX_YUZDE  # varyans yuzdeyle artar: hedefe ulasan en kucuk yuzde
    while alt < ust:
        orta = (alt + ust) // 2
        if laplacian_variance(sharpening_score(orta)) < target:
            alt = orta + 1
        else:
            ust = orta
    result = sharpening_score(ust)
    log(f"   netlik {simdi:.0f} -> {laplacian_variance(result):.0f} (hedef {target:.0f}, unsharp %{ust})")
    return result


# ---------- ana akis ----------

def segment_durations(total_seconds, segment_seconds):
    """Toplam sureyi parcalara boler; son parca kalan kadar (daha kisa) olur."""
    count = math.ceil(total_seconds / segment_seconds - 1e-9)
    return [segment_seconds] * (count - 1) + [round(total_seconds - segment_seconds * (count - 1), 2)]


def first_frame_time(action):
    """Hareket tarifinden baslangic karesi icin sadece ilk an: cumleler ', then' / ' then ' noktasinda kesilir,
    'Then/After/Finally/Next' ile baslayan cumleler atilir; 'gradually/slowly approaches' gibi surec kelimeleri kalabilir."""
    cumleler = []
    for c in re.split(r"(?<=[.!?])\s+", action.strip()):
        if re.match(r"(then|after|afterwards|finally|next|later)\b", c, re.I):
            continue
        c = re.split(r",?\s+(?:and\s+)?then\b", c, maxsplit=1, flags=re.I)[0].strip().rstrip(",.") + "."
        cumleler.append(c)
    return " ".join(cumleler) or action


def segment_is_ready(pdir):
    if not (pdir / "tamam").exists():
        return False
    kareler = sorted(pdir.glob("*.png"))
    sayi = pdir / "kare_sayisi"
    video = pdir.parent / f"{pdir.name}.mp4"
    if sayi.exists():
        beklenen = int(sayi.read_text())
        if beklenen > len(kareler) and video.is_file() and video.stat().st_size > 0:
            return True  # Seyreltilen kareler videodan geri açılır.
        if beklenen > len(kareler):
            raise RuntimeError(f"Parça arşivi eksik: {pdir}")
    if not kareler or any(k.stat().st_size == 0 for k in kareler):
        raise RuntimeError(f"Tamamlanmış parça kareleri eksik: {pdir}")
    return True


def generate_pipeline(folder, actions, fixed_prompt, durations, starting_frame=None, base=None, color_match=0.5, crf=16, log=print, model="wan", mp=None, seed=None, extra_loras=None,
                son_png=None, oran="16:9", netlik=0, bitisler=None, svi=False, svi_onceki=None, yeniden=None):
    """Parcalari sirayla uretir (bitenleri atlar), birlestirir, mp4 yolunu dondurur.
    svi: parcalar arasi SVI devam (anchor = ilk kare, prev = onceki parcanin latent'i); bitis/anahtar karesi varsa kullanilmaz.
    svi_onceki: {"latent": onceki isin son.latent yolu, "anchor": onceki isin anchor PNG'si}: ilk parca da onceki isten SVI ile devam eder.
    ilk_png None ise metinden: once Krea baslangic karesini cizer (oran: BOYUTLAR).
    son_png: son parca bu kareyle biter; tek parca ve ilk_png yoksa baslangic cizilmez, video bu kareye dogru gelir.
    bitisler: parca basina bitis karesi (anahtar kare, PNG bayt ya da None); verilirse son_png'nin yerine gecer.
    taban None ise ComfyUI gecmisindeki son I2V; seed None ise rastgele, parca i seed + i kullanir."""
    oran = legacy_saved_ratio(oran)
    adet = len(actions)
    h3 = model == "h3"
    if h3:  # H3 uses its own native keyframe conditioning.
        from generation import h3 as h3_engine
        svi, bitisler, svi_onceki = False, None, None
        if son_png is None and (folder / "is.json").exists():
            setting = json.loads((folder / "is.json").read_text(encoding="utf-8"))
            for n, extra in enumerate(setting.get("h3_gorseller", [])):
                if extra["rol"] == "son":
                    son_png = (folder / f"h3_gorsel_{n}.png").read_bytes()
                    break
        mp = mp or 0.68
    source = folder / "workflow_kaynak.json"
    if h3:
        base = None
    elif source.exists():  # yeniden baslatmada ayni ayarlarla devam et
        base = json.loads(source.read_text(encoding="utf-8"))
    else:
        base = base or load_workflow_from_history()
        source.write_text(json.dumps(base, ensure_ascii=False, indent=1), encoding="utf-8")

    if starting_frame is None and not (son_png and adet == 1) and not (folder / "p01" / "tamam").exists():
        log("Baslangic karesi metinden ciziliyor (krea)")
        # hareketin tamami ("..., then stops, then ...") tek fotoda ayni kisiyi iki kez cizdiriyordu (2026-11-16 deniz testi): sadece ilk an
        istem = f"{first_frame_time(actions[0])} {fixed_prompt or ''} Only one person in the photo, a single moment.".strip()
        starting_frame = download_file(edit_image(None, istem, "krea", log=log, boyut=oran))
    if starting_frame:
        (folder / "baslangic.png").unlink(missing_ok=True)  # kutuphaneye hardlink olabilir: ustune yazilirsa asil gorsel bozulur
        (folder / "baslangic.png").write_bytes(starting_frame)

    taban_seed = random.randint(0, 2**48) if seed is None else seed
    work = folder.name
    son_adi = upload_image_file(son_png, f"{work}_bitis.png") if son_png and not h3 else None
    if svi and (bitisler or son_png or not prepare_svi()):
        log("SVI devam kullanilmiyor (" + ("bitis/anahtar karesi var" if bitisler or son_png else "SVI LoRA dosyalari yok") + "), eski yol")
        svi = False
    anchor_png = None
    if svi:
        anchor_file = folder / "anchor.png"  # yeniden baslatmada ayni anchor; sonraki "son kareden zincir" isi de bunu kullanir
        if not anchor_file.exists():
            kaynak_png = (svi_onceki or {}).get("anchor") or starting_frame
            if kaynak_png:
                anchor_file.write_bytes(kaynak_png)
        anchor_png = anchor_file.read_bytes() if anchor_file.exists() else None  # metinden ve ilk parca bitmemisse p01'den sonra dolar
    bayrak = folder / "bitir"  # "Burada bitir": biten parcalarla birlestirir, kalanlari uretmez
    for i, hareket in enumerate(actions, 1):
        pdir = folder / f"p{i:02d}"
        if segment_is_ready(pdir):
            log(f"[{i}/{adet}] zaten bitmis, atlaniyor")
            continue
        if bayrak.exists():
            log(f"[{i}/{adet}] kalan parcalar uretilmeyecek, biten parcalarla bitiriliyor")
            break
        svi_ayar = None
        if svi:
            if anchor_png is None and i > 1:  # metinden cizilen zincir: anchor ilk parcanin ilk karesi
                anchor_png = sorted((folder / "p01").glob("*.png"))[0].read_bytes()
                (folder / "anchor.png").write_bytes(anchor_png)
            prev = svi_onceki["latent"] if i == 1 and svi_onceki else (saved_latent(work, i - 1) if i > 1 else None)
            if i == 1 or prev:
                svi_ayar = {"prev": None, "boyut": None}
                if prev:
                    svi_ayar["prev"] = f"zincir_{work}_svi_prev_p{i:02d}.latent"
                    shutil.copyfile(prev, KOK / "input" / svi_ayar["prev"])  # LoadLatent sadece input/ kokunu listeler
                    svi_ayar["boyut"] = latent_dimensions(prev)
                    log(f"[{i}/{adet}] SVI devam: {prev.parent.name}/{prev.name}")
            else:
                log(f"[{i}/{adet}] onceki parcanin latent'i yok, bu parca son kareden (eski yol)")
        if svi_ayar is not None:
            start_time = anchor_png if (i > 1 or svi_onceki) else starting_frame
        elif i == 1:
            start_time = starting_frame
        else:
            starting_frame = starting_frame or sorted((folder / "p01").glob("*.png"))[0].read_bytes()  # metinden: renkler ilk parcanin ilk karesine cekilir
            previous = sorted((folder / f"p{i - 1:02d}").glob("*.png"))[-1].read_bytes()
            start_time = match_colors(previous, starting_frame, color_match) if color_match > 0 else previous
            if netlik > 0:  # referans: Wan'in cizdigi ilk kare (baslangic.png farkli cozunurlukte olabilir)
                start_time = match_sharpness(start_time, sorted((folder / "p01").glob("*.png"))[0].read_bytes(), netlik, log)
        gorsel_adi = upload_image_file(start_time, f"{work}_p{i:02d}_baslangic.png") if start_time else None
        if bitisler:  # anahtar kare: her parca kendi karesiyle biter
            bitis_adi = upload_image_file(bitisler[i - 1], f"{work}_p{i:02d}_bitis.png") if bitisler[i - 1] else None
        else:
            bitis_adi = son_adi if i == adet else None

        if h3:
            onceki_kareler = sorted((folder / f"p{i - 1:02d}").glob("*.png")) if i > 1 else None
            log(f"[{i}/{adet}] H3 {durations[i - 1]} sn: {hareket}")
            start = time.time()
            try:
                output = h3_engine.generate_segment(work, i, f"{hareket} {fixed_prompt or ''}".strip(), mp, durations[i - 1], (taban_seed + i) % 2**64,
                                             f"zincir/{work}/p{i:02d}", yeniden or (lambda: None),
                                             None if onceki_kareler else starting_frame, onceki_kareler, log,
                                             last_frame=son_png if i == adet else None)
            except (Exception, SystemExit):
                if not bayrak.exists():
                    raise
                log(f"[{i}/{adet}] calisan parca durduruldu, biten parcalarla bitiriliyor")
                break
            log(f"   bitti, {int(time.time() - start)} sn")
        else:
            wf, frame = prepare_workflow(base, hareket, fixed_prompt, gorsel_adi, durations[i - 1], taban_seed + i, f"{work}/p{i:02d}", model, mp, extra_loras,
                                        bitis_adi, svi=svi_ayar)
            latent = saved_latent(work, i)
            high = saved_latent(work, i, "high") if not latent and LATENT_HIGH_ID in wf else None
            if latent:
                wf = resume_from_latent(wf, latent, find_node(wf, "VAEDecode"), LATENT_YUKLE_ID, [SAVE_NODE_ID])
                log(f"[{i}/{adet}] kayitli latent bulundu, sadece VAE decode: {latent.name}")
            elif high:
                low = low_sampler(wf, wf[LATENT_HIGH_ID]["inputs"]["samples"][0])
                wf = resume_from_latent(wf, high, low, LATENT_HIGH_YUKLE_ID, [SAVE_NODE_ID, LATENT_NODE_ID])
                log(f"[{i}/{adet}] kayitli HIGH latent bulundu, HIGH atlaniyor, LOW'dan devam: {high.name}")
            log(f"[{i}/{adet}] {frame} kare: {hareket}")
            start = time.time()
            try:
                output = submit_and_wait(wf)
            except (Exception, SystemExit):
                if not bayrak.exists():
                    raise
                log(f"[{i}/{adet}] calisan parca durduruldu, biten parcalarla bitiriliyor")
                break
            log(f"   bitti, {int(time.time() - start)} sn")

        resimler = sorted(output.get(SAVE_NODE_ID, {}).get("images", []), key=lambda r: r["filename"])
        if not resimler:
            if bayrak.exists():  # durdurulan parca bos tamamlanmis sayilmis olabilir
                log(f"[{i}/{adet}] calisan parca durduruldu, biten parcalarla bitiriliyor")
                break
            sys.exit("ComfyUI kare dondurmedi.")
        if pdir.exists():
            shutil.rmtree(pdir)
        pdir.mkdir()
        for j, r in enumerate(resimler):
            (pdir / f"{j:04d}.png").write_bytes(download_file(r))
        if SES_NODE_ID in output:
            (pdir / "ses.flac").write_bytes(download_file(output[SES_NODE_ID]["audio"][0]))
        if svi_ayar and svi_ayar["prev"]:  # birlestirmede bastan SVI_ATILAN kare atilir (anchor kopyasi + onceki latent'in tekrari)
            (pdir / "svi").write_text(str(SVI_ATILAN))
        if h3 and i > 1:  # H3 devam: onceki parcanin son 22 karesi basa sabitlendi, birlestirmede atilir
            (pdir / "svi").write_text(str(h3_engine.DEVAM_KARE))
        (pdir / "tamam").write_text("ok")
    # erken bitirildiyse sadece art arda biten parcalar birlesir; is artik o kadar parcali sayilir (studio_server.is_calistir is.json'u kisaltir)
    biten = 0
    while biten < adet and segment_is_ready(folder / f"p{biten + 1:02d}"):
        biten += 1
    if bayrak.exists():
        bayrak.unlink()
        if biten == 0:
            sys.exit("Biten parca yok, bitirilemedi.")
    adet = biten
    if not (folder / "baslangic.png").exists():  # metinden: galeri ve detay icin ilk kare
        shutil.copyfile(sorted((folder / "p01").glob("*.png"))[0], folder / "baslangic.png")

    # Birlestir: 2. parcadan itibaren ilk kare bir oncekinin son karesiyle ayni, at; SVI parcasinda ilk SVI_ATILAN kare
    birlesik = folder / "kareler"
    if birlesik.exists():
        shutil.rmtree(birlesik)
    birlesik.mkdir()
    n = 0
    atilanlar = []
    for i in range(1, adet + 1):
        extract_frames(folder / f"p{i:02d}")  # parca yeniden: seyreltilmis eski parcalarin kareleri geri
        kareler = sorted((folder / f"p{i:02d}").glob("*.png"))
        isaret = folder / f"p{i:02d}" / "svi"
        atilanlar.append(int(isaret.read_text()) if isaret.exists() else (0 if i == 1 else 1))
        for k in kareler[atilanlar[-1]:]:
            shutil.copyfile(k, birlesik / f"{n:06d}.png")
            n += 1

    fps = model_fps(model)
    target = folder / f"{work}.mp4"
    ses = ["-c:v", "libx264"]
    sesler = [folder / f"p{i:02d}" / "ses.flac" for i in range(1, adet + 1)]
    if all(p.exists() for p in sesler):
        # goruntuyle ayni: 2. parcadan itibaren ilk karenin suresi kadar ses atilir
        girdiler = [a for p in sesler for a in ("-i", str(p))]
        kes = "".join(f"[{i + 1}:a]atrim=start={atilanlar[i] / fps},asetpts=PTS-STARTPTS[a{i}];" for i in range(adet))
        birlestir = kes + "".join(f"[a{i}]" for i in range(adet)) + f"concat=n={adet}:v=0:a=1[a]"
        ses = [*girdiler, "-filter_complex", birlestir, "-map", "0:v", "-map", "[a]", "-c:a", "aac", "-b:a", "192k", "-c:v", "libx264"]
    temporary_target = target.with_name(f".{target.stem}.partial.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps),
                    "-i", str(birlesik / "%06d.png"), *ses, "-crf", str(crf),
                    "-preset", "slow", "-pix_fmt", "yuv420p", str(temporary_target)], check=True)
    temporary_target.replace(target)
    # son parcanin latent'i saklanir: "son kareden zincir" yeni isi SVI ile buradan devam eder (birkac MB)
    son_latent = saved_latent(work, adet)
    if son_latent:
        shutil.copyfile(son_latent, folder / "son.latent")
    # ara dosyalar: birlesik kare kopyasi ve ComfyUI'in kaydettigi kareler/parca videolari (hepsi pXX'e indirildi)
    shutil.rmtree(birlesik)
    shutil.rmtree(OUTPUT / "zincir" / work, ignore_errors=True)
    shutil.rmtree(OUTPUT / "video" / "zincir" / work, ignore_errors=True)
    shutil.rmtree(OUTPUT / "latents" / "zincir" / work, ignore_errors=True)
    for p in (KOK / "input").glob(f"zincir_{work}_*.latent"):
        p.unlink()
    if h3:
        h3_engine.clear_temporary_files(work)
    for i in range(1, adet + 1):  # video hazir: parca kareleri ilk + son 22'ye iner (pXX.mp4 yedek)
        reduce_frames(folder / f"p{i:02d}", fps)
    log(f"Hazir: {target}  ({n} kare, {n / fps:.1f} sn)")
    from generation import voice as voice_conversion  # zincir_seedvc zincir'i import eder: dongu olmasin diye burada
    if ses_hedef := voice_conversion.target_audio(folder):  # is klasorunde ses_hedef.wav: ses tum videoda bu sese cevrilir
        voice_conversion.translate(target, ses_hedef, log)
    return target


# ---------- ses (videodan sese: MMAudio) ----------

SES_MODELLER = ("mmaudio", "mmaudio_nsfw")  # LTX ses 2026-11-28 kaldirildi
# uzun video bu kadarlik parcalara bolunur: MMAudio 8 sn ile egitilmis
SES_PARCA_SN = {"mmaudio": 8, "mmaudio_nsfw": 8}
MMAUDIO_FPS = 25  # synchformer 25 fps okur, clip kareleri bundan secilir
MMAUDIO_ADIM = 50
MMAUDIO_NEGATIF = "music, speech, talking, singing, static, beeps, male voice, male moaning, male groaning, male grunting, humming"
# NSFW: phazei/NSFW_MMaudio, ayni large_44k mimarisi
MMAUDIO_MODELLER = {"mmaudio": "mmaudio_large_44k_v2_fp16.safetensors", "mmaudio_nsfw": "mmaudio_large_44k_nsfw_gold_8.5k_final_fp16.safetensors"}

MMAUDIO_YUKLEYICILER = {
    "1": {"class_type": "MMAudioModelLoader", "inputs": {"base_precision": "fp16"}},
    "2": {"class_type": "MMAudioFeatureUtilsLoader", "inputs": {"vae_model": "mmaudio_vae_44k_fp16.safetensors", "synchformer_model": "mmaudio_synchformer_fp16.safetensors",
                                                               "clip_model": "apple_DFN5B-CLIP-ViT-H-14-384_fp16.safetensors", "mode": "44k", "precision": "fp16"}},
}


def video_info(video):
    """(genislik, yukseklik, sure sn)"""
    output = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                            "-of", "json", str(video)], capture_output=True, text=True, check=True).stdout
    j = json.loads(output)
    return j["streams"][0]["width"], j["streams"][0]["height"], float(j["format"]["duration"])


def best_version(video):
    """Videonun RIFE (_NNfps) / buyutulmus (_2x) surumlerinden en buyuk cozunurluklu olani, esitse en yuksek fps'lisi.
    Sure hepsinde ayni, ses goruntuyu kopyaladigi icin sesli surum de bu kalitede olur."""
    surumler = [p for p in video.parent.glob(f"{glob.escape(video.stem)}*.mp4") if re.fullmatch(rf"{re.escape(video.stem)}(_\d+fps)?(_2x)?\.mp4", p.name)]

    def kalite(p):
        j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate",
                                       "-of", "json", str(p)], capture_output=True, text=True, check=True).stdout)["streams"][0]
        pay, payda = j["r_frame_rate"].split("/")
        return j["width"] * j["height"], int(pay) / int(payda)
    return max(surumler, key=kalite)


def next_audio(folder, name):
    """Her deneme ayri dosya: <ad>_ses1.mp4, <ad>_ses2.mp4 ..."""
    n = 1
    while (folder / f"{name}_ses{n}.mp4").exists():
        n += 1
    return folder / f"{name}_ses{n}.mp4"


@legacy_parameters(parcalar="parts", hedef="target", adim="step")
def add_audio(video, parts, target, model="mmaudio", step=MMAUDIO_ADIM, log=print, perde=0):
    """Videoya MMAudio ile ses uretir, goruntu aynen kopyalanir.
    parcalar: [(sure_sn, prompt)], toplami video suresi. perde: yarim ton; MMAudio'nun kalin seslerini sure degismeden yukseltir."""
    seed, start = random.randint(0, 2**48), 0.0
    wf = copy.deepcopy(MMAUDIO_YUKLEYICILER)
    wf["1"]["inputs"]["mmaudio_model"] = MMAUDIO_MODELLER[model]
    for i, (sn, prompt) in enumerate(parts, 1):
        wf[f"p{i}_0"] = {"class_type": "VHS_LoadVideoPath", "inputs": {
            "video": str(video), "force_rate": MMAUDIO_FPS, "custom_width": 0, "custom_height": 0,
            "frame_load_cap": math.ceil(sn * MMAUDIO_FPS), "skip_first_frames": round(start * MMAUDIO_FPS), "select_every_nth": 1}}
        wf[f"p{i}_6"] = {"class_type": "MMAudioSampler", "inputs": {"mmaudio_model": ["1", 0], "feature_utils": ["2", 0], "images": [f"p{i}_0", 0],
                                                                  "duration": sn, "steps": step, "cfg": 4.5, "seed": seed + i, "prompt": prompt,
                                                                  "negative_prompt": MMAUDIO_NEGATIF, "mask_away_clip": False, "force_offload": True}}
        wf[f"p{i}_7"] = {"class_type": "SaveAudio", "inputs": {"audio": [f"p{i}_6", 0], "filename_prefix": f"zincir/ses/{target.stem}_p{i:02d}"}}
        start += sn

    log(f"Ses: {len(parts)} parca uretiliyor (MMAudio, {step} adim)...")
    output = submit_and_wait(wf)
    return merge_audio(video, parts, target, output, log, perde)


def merge_audio(video, segments, target, output, log=print, pitch_shift=0):
    """Parca seslerini (cikti[p<i>_7]) indirip videoya ekler."""
    gecici = target.parent / f"{target.stem}_parcalar"
    gecici.mkdir(exist_ok=True)
    sesler = []
    for i in range(1, len(segments) + 1):
        path = gecici / f"p{i:02d}.flac"
        info = output[f"p{i}_7"]["audio"][0]
        path.write_bytes(download_file(info))
        (OUTPUT / info["subfolder"] / info["filename"]).unlink(missing_ok=True)
        sesler.append(path)

    girdiler = [a for p in sesler for a in ("-i", str(p))]
    kes = "".join(f"[{i + 1}:a]atrim=end={sn},asetpts=PTS-STARTPTS[a{i}];" for i, (sn, _) in enumerate(segments))
    birlestir = kes + "".join(f"[a{i}]" for i in range(len(segments))) + f"concat=n={len(segments)}:v=0:a=1[a]"
    if pitch_shift:
        birlestir = birlestir[:-3] + f"[b];[b]rubberband=pitch={2 ** (pitch_shift / 12):.5f}:pitchq=quality:formant=preserved,apad[a]"  # apad: -shortest video suresini kisaltmasin
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), *girdiler, "-filter_complex", birlestir,
                    "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(target)], check=True)
    shutil.rmtree(gecici)
    log(f"Ses hazir: {target}")
    return target


SEYREK_SON = 22  # is bitince parcada kalan son kare (H3 devami 22 kare ister; "son kareden zincir" ve parca kapagi son kareyi okur)


def reduce_frames(pdir, fps):
    """Is bitince (2026-12-07): parcanin karelerini kayipsiza yakin pXX.mp4'e yazar, ilk + son SEYREK_SON kare disindaki PNG'leri siler.
    5 sn 0.68 MP parca ~104 MB -> ~20 MB. Butun kareler gerekirse (parca yeniden sonrasi birlestirme) kareleri_ac geri cikarir."""
    kareler = sorted(pdir.glob("*.png"))
    if len(kareler) <= SEYREK_SON + 1:
        return
    video = pdir.parent / f"{pdir.name}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(pdir / "%04d.png"),
                    "-c:v", "libx264", "-crf", "12", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(video)], check=True)
    (pdir / "kare_sayisi").write_text(str(len(kareler)))
    for k in kareler[1:-SEYREK_SON]:
        k.unlink()


def extract_frames(pdir):
    """kareleri_seyrelt'in tersi: eksik kareleri pXX.mp4'ten geri cikarir (kalan PNG'ler de videodan yazilir, hepsi ayni kaynaktan)."""
    sayi = pdir / "kare_sayisi"
    video = pdir.parent / f"{pdir.name}.mp4"
    if not sayi.exists() or not video.exists() or len(list(pdir.glob("*.png"))) >= int(sayi.read_text()):
        return
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-start_number", "0", str(pdir / "%04d.png")], check=True)
    sayi.unlink()


def segment_frame_count(pdir):
    sayi = pdir / "kare_sayisi"
    return int(sayi.read_text()) if sayi.exists() else len(list(pdir.glob("*.png")))


def add_pipeline_audio(folder, actions, fixed_prompt, audio_tracks, fps, model="mmaudio", steps=MMAUDIO_ADIM, log=print, pitch_shift=0):
    """Zincir videosuna parca parca ses. MMAudio goruntuyu kendisi gordugu icin sadece ses tarifi alir
    (hareketler/sabit eski H3 icindi, imza degismesin diye duruyor)."""
    name = folder.name
    # parca sinirlari birlestirmeyle ayni: 2. parcadan itibaren ilk kare atilmisti
    kare_sayilari = [segment_frame_count(folder / f"p{i:02d}") - (i > 1) for i in range(1, len(audio_tracks) + 1)]
    parts = [(kare / fps, prompt) for kare, prompt in zip(kare_sayilari, audio_tracks)]
    return add_audio(best_version(folder / f"{name}.mp4"), parts, next_audio(folder, name), model, steps, log, pitch_shift)


def add_video_audio(video, description, model="mmaudio", steps=MMAUDIO_ADIM, log=print, pitch_shift=0):
    """Herhangi bir videoya (ComfyUI ciktisi) ses: modelin parca suresine gore esit parcalar, hepsine ayni tarif."""
    duration = video_info(video)[2]
    count = max(1, math.ceil(duration / SES_PARCA_SN[model] - 1e-9))
    return add_audio(best_version(video), [(duration / count, description)] * count, next_audio(video.parent, video.stem), model, steps, log, pitch_shift)


# ---------- baslangic gorselini duzenleme ----------
# krea klasik i2i: sonucu tarif eden prompt ister, guc = denoise
# (dusuk = kompozisyon korunur). Yukleyici ciktilari: model, clip, vae.

DUZENLE_MODELLER = {
    "krea":{"yukle": {"1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "pornmasterKrea2_v25Turbo_bf16.safetensors"}},
                       "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_4b_fp8_scaled.safetensors", "type": "krea2", "device": "default"}},
                       "3": {"class_type": "VAELoader", "inputs": {"vae_name": "wan_2.1_vae.safetensors"}}},
             "model": ["1", 0], "clip": ["2", 0], "vae": ["3", 0],
             "ornek": {"steps": 8, "cfg": 1, "sampler_name": "euler", "scheduler": "simple"}, "negatif": "", "sabit_lora": True},
    # Z-Image Turbo (2026-11-14): resmi int8 sablonu (shift 3, 8 adim, cfg 1, res_multistep). cfg 1'de negatif kullanilmaz.
    # Flux VAE (ae) -> 16 kanalli latent: EmptySD3LatentImage. Krea LoRA'lari bu modelde calismaz.
    "zimage": {"yukle": {"1": {"class_type": "UNETLoader", "inputs": {"unet_name": "z_image_turbo_int8_convrot.safetensors", "weight_dtype": "default"}},
                         "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_3_4b_fp8_mixed.safetensors", "type": "lumina2", "device": "default"}},
                         "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
                         "ms": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": 3}}},
               "model": ["ms", 0], "clip": ["2", 0], "vae": ["3", 0], "latent": "EmptySD3LatentImage", "lorasiz": True,
               "ornek": {"steps": 8, "cfg": 1, "sampler_name": "res_multistep", "scheduler": "simple"}, "negatif": ""},
}


# ~1 MP, kenarlar 64'un kati.
BOYUTLAR = {"16:9": (1344, 768), "9:16": (768, 1344), "4:3": (1152, 864), "3:4": (864, 1152), "4:5": (1024, 1280), "5:4": (1280, 1024), "1:1": (1024, 1024),
            "2:3": (832, 1248), "3:2": (1248, 832), "21:9": (1536, 640), "9:21": (640, 1536), "16:3": (2304, 432), "3:4_3mp": (864, 1152), "21:9_3mp": (1536, 640), "16:3_3mp": (2304, 432), "16:3_6mp": (2304, 432), "3:4_35mp": (864, 1152), "3:4_6mp": (864, 1152), "4:3_6mp": (1152, 864), "3:2_6mp": (1248, 832), "2:3_6mp": (832, 1248), "3:4_4k": (864, 1152), "4k": (1344, 768)}  # 16:3: 3 monitor duvar kagidi (2026-11-29)
# ~2 MP temel oranlar; Krea metinden-gorsel varsayilani KREA_DEFAULT_MP ile olceklenir.
# Bu kartta 1MP en yavas (ComfyUI kucuk iste
# Krea'yi VRAM'e fazla yukleyip aktivasyonlari tasiriyor): 1MP ~100 sn, 2MP ~68 sn (olcumler comfyui-wan.md). i2i/k2e/video BOYUTLAR'da kalir.
BOYUTLAR_2MP = {"16:9": (1920, 1088), "9:16": (1088, 1920), "4:3": (1600, 1216), "3:4": (1216, 1600), "4:5": (1280, 1600), "5:4": (1600, 1280), "1:1": (1408, 1408),
                "2:3": (1152, 1728), "3:2": (1728, 1152), "21:9": (2176, 896), "9:21": (896, 2176), "16:3": (3072, 576), "3:4_3mp": (1536, 2048), "21:9_3mp": (2688, 1152), "16:3_3mp": (4096, 768), "16:3_6mp": (5632, 1056), "3:4_35mp": (1600, 2176), "3:4_6mp": (2112, 2816), "4:3_6mp": (2816, 2112), "3:2_6mp": (3008, 2000), "2:3_6mp": (2000, 3008), "3:4_4k": (2496, 3328), "4k": (3840, 2160)}  # 4k: UHD 16:9 duvar kagidi testi (2026-12-06)  # 3:4_3mp: 3MP hiz testi (2026-12-06)
# Her temel oran icin 3/6/8 MP (2026-12-07): "<oran>_3mp" / "_6mp" / "_8mp", kenarlar 16'nin kati.
# Elle yazilmis olanlar (16:3_6mp gibi) korunur. Kare ornegi: 1:1_6mp.
for _ad in ("16:9", "9:16", "4:3", "3:4", "4:5", "5:4", "1:1", "2:3", "3:2", "21:9", "9:21", "16:3"):
    _w, _h = BOYUTLAR_2MP[_ad]
    for _mp in (3, 6, 8):
        _k = (_mp * 1_000_000 / (_w * _h)) ** 0.5
        BOYUTLAR_2MP.setdefault(f"{_ad}_{_mp}mp", (round(_w * _k / 16) * 16, round(_h * _k / 16) * 16))
        BOYUTLAR.setdefault(f"{_ad}_{_mp}mp", BOYUTLAR[_ad])


# Krea2Edit (custom_nodes/comfyui-krea2edit): Krea 2 ile talimatla duzenleme, kisiyi korumaya calisir. Ayarlar paketin ornek workflow'undan.
# deger: (yukleyici, LoRA); SNOFS merge'de identity edit v1.2 + NSFW LoKr gomulu (int8, pornmaster ile ayni boyut).
KREA2EDIT = {
    "k2e": ({"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "pornmasterKrea2_v25Turbo_bf16.safetensors"}}, "krea2_identity_edit_v2.safetensors"),
    "k2e_genel": ({"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "pornmasterKrea2_v25Turbo_bf16.safetensors"}}, "krea2_general_edit_v2.safetensors"),
    # Poz/kadraj degisimi (2026-11-05): identity edit "restage" icin egitildi; beside = kaynagin yerlesim kilidi kalkar, yuz bilgisi akar.
    "k2e_poz": ({"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "pornmasterKrea2_v25Turbo_bf16.safetensors"}}, "krea2_identity_edit_v2.safetensors"),
}
# Model basina ayar; yazilmayan modeller eski (yuzu en iyi koruyan) ayarda kalir. ref_boost 4 + aligned pozu kilitliyordu.
KREA2EDIT_AYAR = {"k2e_poz": {"ref_boost": 1, "ref_position": "beside (right of target)", "grounding_px": 768}}
KREA2EDIT_VARSAYILAN = {"ref_boost": 4, "ref_position": "aligned (trained)", "grounding_px": 1024}


def production_image_mp(mp=None):
    if mp is not None:
        return mp
    from twod.presets import image_mp
    return image_mp()


@legacy_parameters(ad="name", ek="extra", boyut="size", ek_lora="extra_lora")
def krea2edit_wf(name, prompt, seed, model, lora_override=None, extra=None, size=None, extra_lora=None, mp=None, **ayar):
    """ad: yuklu gorsel; cikti production preset MP degerinde. ek: ikinci referans (kisi), ad sahne olarak yerinde kalir, kisi yanina yerlesir. ayar: ref_boost / ref_position / grounding_px ile model ayarini ezer (test icin)."""
    yukle, lora = KREA2EDIT[model]
    lora = lora_override or lora
    a = {**KREA2EDIT_VARSAYILAN, **KREA2EDIT_AYAR.get(model, {}), **ayar}
    wf = {"c": yukle,
          "t": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_4b_fp8_scaled.safetensors", "type": "krea2", "device": "default"}},
          "v": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_image_vae.safetensors"}},
          "g": {"class_type": "LoadImage", "inputs": {"image": name}},
          "s": {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["g", 0], "upscale_method": "lanczos", "megapixels": production_image_mp(mp), "resolution_steps": 16}},
          "b": {"class_type": "GetImageSize", "inputs": {"image": ["s", 0]}}}
    model_ = ["c", 0]
    if lora:
        wf["l"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": model_, "lora_name": lora, "strength_model": 1}}
        model_ = ["l", 0]
    for i, (ln, gc) in enumerate(extra_lora or []):  # arayuzden secilen ek LoRA'lar (Krea 2 icin egitilmis olmali)
        wf[f"x{i}"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": model_, "lora_name": ln, "strength_model": gc}}
        model_ = [f"x{i}", 0]
    wf.update({
        "se": {"class_type": "VAEEncode", "inputs": {"pixels": ["s", 0], "vae": ["v", 0]}},
        "e": {"class_type": "EmptySD3LatentImage", "inputs": {"width": ["b", 0], "height": ["b", 1], "batch_size": 1}},
        "mp": {"class_type": "Krea2EditModelPatch", "inputs": {"model": model_, "source_latent": ["se", 0], "ref_boost": a["ref_boost"], "ref_boost_a": 1,
                                                                "ref_position": a["ref_position"], "ref_position_a": "aligned (trained)",
                                                                "fit_mode": "fit", "vae": ["v", 0], "source_image": ["s", 0], "target_latent": ["e", 0]}},
        "p": {"class_type": "Krea2EditGroundedEncode", "inputs": {"clip": ["t", 0], "prompt": prompt, "image": ["s", 0], "grounding_px": a["grounding_px"]}},
        "n": {"class_type": "Krea2EditGroundedEncode", "inputs": {"clip": ["t", 0], "prompt": "", "image": ["s", 0], "grounding_px": a["grounding_px"]}},
        "6": {"class_type": "KSampler", "inputs": {"model": ["mp", 0], "positive": ["p", 0], "negative": ["n", 0], "latent_image": ["e", 0],
                                                   "seed": seed, "steps": 10, "cfg": 1, "sampler_name": "euler", "scheduler": "simple", "denoise": 1}},
        "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["v", 0]}},
    })
    if extra:  # iki referans da secilen uretim cozunurlugunu kullanir
        wf["g2"] = {"class_type": "LoadImage", "inputs": {"image": extra}}
        wf["s2"] = {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["g2", 0], "upscale_method": "lanczos", "megapixels": wf["s"]["inputs"]["megapixels"], "resolution_steps": 16}}
        wf["se2"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["s2", 0], "vae": ["v", 0]}}
        wf["mp"]["inputs"].update(source_latent_b=["se2", 0], source_image_b=["s2", 0], ref_position="beside (right of target)")
        for k in ("p", "n"):
            wf[k]["inputs"]["image_b"] = ["s2", 0]
    if size in BOYUTLAR:  # cikti orani kaynaktan farkli (2026-11-08): fit_mode fit kaynagi kirpmadan ortalar, poza kadraj payi kalir
        w, h = BOYUTLAR[size]
        k = (wf["s"]["inputs"]["megapixels"] * 2**20 / (w * h)) ** 0.5
        wf["e"]["inputs"].update(width=round(w * k / 16) * 16, height=round(h * k / 16) * 16)
    return wf


KREA_OTOMATIK_LORA_DOSYASI = KOK / "user" / "zincir_krea_otomatik_loralar.json"


def automatic_krea_lora_settings():
    if KREA_OTOMATIK_LORA_DOSYASI.is_file():
        return json.loads(KREA_OTOMATIK_LORA_DOSYASI.read_text(encoding="utf-8"))
    return [{"dosya": "realism_engine_krea2_v3.1.safetensors", "guc": 0.6, "aktif": True}]


def automatic_krea_loras(m, secili):
    if not m.get("sabit_lora"):
        return []
    ayarlar = [l for l in automatic_krea_lora_settings() if l["aktif"] and l["dosya"] not in secili]
    if not ayarlar:
        return []
    dosyalar = lora_files()
    registered = {}
    return [(l["dosya"], l["guc"]) for l in ayarlar
            if model_name("loras", l["dosya"]) in dosyalar
            or registered_lora(model_name("loras", l["dosya"]), SUNUCU, registered)]


def fixed_krea_lora(m, ek_lora):
    liste = [tuple(x) for x in ek_lora or []]
    return liste + automatic_krea_loras(m, {ad for ad, _ in liste})


@legacy_parameters(ek_lora="extra_lora")
def lora_chain(wf, model, extra_lora):
    """model dugumunun ardina LoraLoaderModelOnly'leri zincirler, sonuncunun cikisini dondurur."""
    for i, (ln, gc) in enumerate(extra_lora or []):
        wf[f"x{i}"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": model, "lora_name": ln, "strength_model": gc}}
        model = [f"x{i}", 0]
    return model


def legacy_saved_ratio(value):
    """Kaydedilmis islerdeki eski oran anahtarini oku."""
    if not isinstance(value, str):
        return value
    oran, ayirac, preset = value.partition("_")
    return {"yatay": "16:9", "dikey": "9:16", "kare": "1:1"}.get(oran, oran) + ayirac + preset


def image_dimensions(aspect_ratio, mp=None):
    w, h = BOYUTLAR_2MP.get(aspect_ratio, BOYUTLAR[aspect_ratio])
    if mp:  # istege bagli megapiksel (MP-sure olcumu, 2026-12-06): oran boyuttan, kenarlar 64'un kati
        o = w / h
        h = max(64, round((mp * 1e6 / o) ** 0.5 / 64) * 64)
        w = max(64, round(h * o / 64) * 64)
    return w, h


KREA_DEFAULT_MP = 6


def krea_image_dimensions(aspect_ratio, mp=None):
    if mp is None and ":" in aspect_ratio and "_" not in aspect_ratio:
        mp = production_image_mp()
    return image_dimensions(aspect_ratio, mp)


def t2i_wf(m, aspect_ratio, prompt, seed, extra_loras=None, fixed_lora=True, steps=None, mp=None, shift=None):
    w, h = krea_image_dimensions(aspect_ratio, mp) if m.get("sabit_lora") else image_dimensions(aspect_ratio, mp)
    wf = dict(m["yukle"])
    model = lora_chain(wf, m["model"], fixed_krea_lora(m, extra_loras) if fixed_lora else [tuple(x) for x in extra_loras or []])
    if shift:  # istege bagli sabit shift (yuksek MP kumas grenini test, 2026-12-06); Krea2 varsayilani 1.15. base=max -> cozunurlukten bagimsiz
        wf["ms"] = {"class_type": "ModelSamplingFlux", "inputs": {"model": model, "max_shift": shift, "base_shift": shift, "width": w, "height": h}}
        model = ["ms", 0]
    wf.update({
        "e": ({"class_type": "EmptySD3LatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}} if m.get("latent") == "EmptySD3LatentImage"
              else {"class_type": "EmptyHunyuanLatentVideo", "inputs": {"width": w, "height": h, "length": 1, "batch_size": 1}}),
        "p": {"class_type": "CLIPTextEncode", "inputs": {"clip": m["clip"], "text": prompt}},
        "n": {"class_type": "CLIPTextEncode", "inputs": {"clip": m["clip"], "text": m["negatif"]}},
        "6": {"class_type": "KSampler", "inputs": dict(m["ornek"], **({"steps": steps} if steps else {}), model=model, positive=["p", 0], negative=["n", 0],
                                                       latent_image=["e", 0], seed=seed, denoise=1)},  # adim: istege bagli adim sayisi (hiz testi, 2026-12-06)
        # >2.5MP'de duz VAEDecode sampler sonrasi RAM'i tasirip ComfyUI'i dusuruyordu (3MP testi, 2026-12-06): parcali decode
        "7": ({"class_type": "VAEDecodeTiled", "inputs": {"samples": ["6", 0], "vae": m["vae"], "tile_size": 512, "overlap": 64,
                                                          "temporal_size": 64, "temporal_overlap": 8}} if w * h > 2_500_000
              else {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": m["vae"]}}),
    })
    return wf


# Bolgesel iki karakter (2026-12-06): ComfyUI-Krea2-Regional (custom_nodes, e88207a). Iki LoRA ayni anda global
# yuklenince kisiler ikiz cikiyordu; burada her LoRA yalniz kendi yarisina uygulanir. Calisan ayar (test edildi):
# guc 1.3, restrict_img_attn kapali (acikken iki maske arasinda ucuncu "melez" kisi cikti), maskeler bosluksuz yari yariya.
BOLGESEL_GUC = 1.3


def regional_loras(x):
    """Bolgenin LoRA listesi: yeni bicim "loralar", eski bicim tek "lora". LoRA'siz bolge (bos manzara seridi,
    3 ekran duvar kagidi testi 2026-12-06) bos liste doner."""
    if not (x.get("loralar") or x.get("lora")):
        return []
    if x.get("loralar"):
        return [{"dosya": l["dosya"], "guc": l.get("guc", BOLGESEL_GUC)} for l in x["loralar"]]
    return [{"dosya": x["lora"], "guc": x.get("guc", BOLGESEL_GUC)}]


def get_regions(regional):
    """Bolgesel isin kisi listesi (soldan saga): yeni bicim {"bolgeler": [...]}, eski bicim {"sol", "sag"}."""
    return regional.get("bolgeler") or [regional["sol"], regional["sag"]]


@legacy_parameters(boyut="size", sahne="scene", loralar="loras", adim="step")
def regional_workflow(m, size, scene, bolgeler, seed, *, yon="yatay", sinirlar=None, maske_modu=None, mp=None, loras=None, step=None, shift=None):
    """Bölge maskelerini seçilen eksende boşluksuz yerleştirir."""
    w, h = krea_image_dimensions(size, mp)
    wf = dict(m["yukle"])
    secili = {l["dosya"] for x in bolgeler for l in regional_loras(x)}
    ortak_loralar = list(loras or [])
    secili.update(ad for ad, _ in ortak_loralar)
    model = lora_chain(wf, m["model"], ortak_loralar + automatic_krea_loras(m, secili))
    if shift:
        wf["ms"] = {"class_type": "ModelSamplingFlux", "inputs": {"model": model, "max_shift": shift, "base_shift": shift, "width": w, "height": h}}
        model = ["ms", 0]
    wf.update({
        "m0": {"class_type": "SolidMask", "inputs": {"value": 0.0, "width": w, "height": h}},
        "neg": {"class_type": "CLIPTextEncode", "inputs": {"clip": m["clip"], "text": m["negatif"]}},
        "tb": {"class_type": "CLIPTextEncode", "inputs": {"clip": m["clip"], "text": scene}},
        "e": {"class_type": "EmptySD3LatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
    })
    uzunluk = h if yon == "dikey" else w
    n, previous = len(bolgeler), None
    kenarlar = ([uzunluk * i // n for i in range(n + 1)] if sinirlar is None
                else [uzunluk * yuzde // 100 for yuzde in [0, *sinirlar, 100]])
    for b, x in enumerate(bolgeler):
        start, bit = kenarlar[b:b + 2]
        mw, mh = (w, bit - start) if yon == "dikey" else (bit - start, h)
        mx, my = (0, start) if yon == "dikey" else (start, 0)
        wf[f"s{b}"] = {"class_type": "SolidMask", "inputs": {"value": 1.0, "width": mw, "height": mh}}
        wf[f"k{b}"] = {"class_type": "MaskComposite", "inputs": {"destination": ["m0", 0], "source": [f"s{b}", 0], "x": mx, "y": my, "operation": "add"}}
        wf[f"t{b}"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": m["clip"], "text": x["prompt"]}}
        lz = None
        for i, l in enumerate(regional_loras(x)):
            wf[f"l{b}_{i}"] = {"class_type": "Krea2LoRA", "inputs": dict({"lora_name": l["dosya"], "strength": l["guc"]}, **({"prev_loras": lz} if lz else {}))}
            lz = [f"l{b}_{i}", 0]
        wf[f"r{b}"] = {"class_type": "Krea2RegionalPrompt", "inputs": dict({"conditioning": [f"t{b}", 0], "mask": [f"k{b}", 0]},
                                                                         **({"loras": lz} if lz else {}),
                                                                         **({"prev_regions": previous} if previous else {}))}
        previous = [f"r{b}", 0]
    if maske_modu is None:
        maske_modu = "adaptif" if sinirlar is None else "sabit"
    wf["ap"] = {"class_type": "Krea2ApplyRegional", "inputs": {
        "model": model, "conditioning": ["tb", 0], "regions": previous, "restrict_img_attn": False, "exclusive_masks": True,
        "adaptive_masks": "refine boxes" if maske_modu == "adaptif" else "off", "adaptive_steps": 2, "adaptive_threshold": 0.85, "base_loras_exclude_regions": False,
        "region_lock_strength": 0.0, "region_lock_start": 0.25, "region_lock_end": 0.7, "restrict_end_percent": 1.0}}
    wf["6"] = {"class_type": "KSampler", "inputs": dict(m["ornek"], **({"steps": step} if step else {}), model=["ap", 0], positive=["ap", 1], negative=["neg", 0],
                                                        latent_image=["e", 0], seed=seed, denoise=1)}
    # >2.5MP'de parcali decode (i2i_wf ile ayni sinir); 6MP 3 ekran testi 2026-12-06 tiled ile sorunsuz
    wf["7"] = ({"class_type": "VAEDecodeTiled", "inputs": {"samples": ["6", 0], "vae": m["vae"], "tile_size": 512, "overlap": 64,
                                                           "temporal_size": 64, "temporal_overlap": 8}} if w * h > 2_500_000
               else {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": m["vae"]}})
    return wf


@legacy_parameters(ad="name", guc="strength", ek_lora="extra_lora")
def i2i_wf(m, name, prompt, seed, strength, extra_lora=None, mp=None):
    wf = dict(m["yukle"])
    model = lora_chain(wf, m["model"], fixed_krea_lora(m, extra_lora))
    wf.update({
        "4": {"class_type": "LoadImage", "inputs": {"image": name}},
        "s": {"class_type": "ImageScaleToTotalPixels", "inputs": {"image": ["4", 0], "upscale_method": "lanczos", "megapixels": production_image_mp(mp), "resolution_steps": 16}},
        "e": {"class_type": "VAEEncode", "inputs": {"pixels": ["s", 0], "vae": m["vae"]}},
        "p": {"class_type": "CLIPTextEncode", "inputs": {"clip": m["clip"], "text": prompt}},
        "n": {"class_type": "CLIPTextEncode", "inputs": {"clip": m["clip"], "text": m["negatif"]}},
        "6": {"class_type": "KSampler", "inputs": dict(m["ornek"], model=model, positive=["p", 0], negative=["n", 0], latent_image=["e", 0],
                                                       seed=seed, denoise=strength)},
        "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": m["vae"]}},
    })
    return wf


@legacy_parameters(guc="strength", boyut="size", loralar="loras", adim="step")
def edit_image(image_bytes, prompt, model="krea", strength=0.6, log=print, size="16:9", ek_png=None, loras=None, seed=None, bolgesel=None, step=None, mp=None, shift=None, recovery_id=None):
    """Gorseli Ingilizce prompt ile duzenler: k2e'de talimat, krea'da sonucun tarifi.
    png_bayt None ise krea metinden yeni gorsel cizer (boyut: BOYUTLAR).
    ek_png: k2e'de ikinci referans.
    seed: None ise rastgele ("Tekrarla"da ayni seed verilebilir).
    output/duzenle altina kaydeder; ComfyUI cikti bilgisini (+ kullanilan seed) dondurur."""
    ts = time.strftime("%Y%m%d-%H%M%S")  # yuklenen girdi ve cikti ayni adla eslesir (silerken ikisi birden gider)
    seed = random.randint(0, 2**48) if seed is None else int(seed)
    mp = production_image_mp(mp)
    # Bos metinden uretim, modeli otomatik LoRA'lar olmadan dener.
    empty = not prompt.strip()
    if bolgesel:  # bolgesel: {"bolgeler": [...]} soldan saga kisiler; prompt ortak sahne
        bl = get_regions(bolgesel)
        wf = regional_workflow(DUZENLE_MODELLER[model], size, prompt, bl, seed,
                         yon=bolgesel.get("yon", "yatay"), sinirlar=bolgesel.get("sinirlar"), mp=mp,
                         maske_modu=bolgesel.get("maske_modu"), loralar=loras, adim=step, shift=shift)
        log(f"Bolgesel gorsel ciziliyor ({size}, {len(bl)} kisi): {' | '.join('+'.join(l['dosya'] for l in regional_loras(x)) for x in bl)}: {prompt}")
    elif model in KREA2EDIT:
        extra = upload_image_file(ek_png, f"duzenle_{ts}_ek.png", "girdi") if ek_png else None
        wf = krea2edit_wf(upload_image_file(image_bytes, f"duzenle_{ts}.png", "girdi"), prompt, seed, model, ek=extra, boyut=size, ek_lora=loras, mp=mp)
        log(f"Gorsel duzenleniyor ({model}): {prompt}")
    elif image_bytes is None:
        wf = t2i_wf(DUZENLE_MODELLER[model], size, prompt, seed, loras, fixed_lora=not empty, steps=step, mp=mp, shift=shift)
        log(f"Gorsel ciziliyor ({model}, {size}): {prompt or '(bos prompt, otomatik LoRA yok)'}")
    else:
        wf = i2i_wf(DUZENLE_MODELLER[model], upload_image_file(image_bytes, f"duzenle_{ts}.png", "girdi"), prompt, seed, strength, loras, mp=mp)
        log(f"Gorsel duzenleniyor ({model}, guc {strength}): {prompt}")
    prefix = f"studio_{recovery_id}" if recovery_id else ts
    wf["8"] = {"class_type": "SaveImage", "inputs": {"images": ["7", 0], "filename_prefix": f"duzenle/{prefix}"}}
    start = time.time()
    output = submit_and_wait(wf)
    log(f"   bitti, {int(time.time() - start)} sn")
    return dict(output["8"]["images"][0], seed=seed)


# ---------- anahtar kare (karakter koruma) ----------
# Her parcanin bitis karesi ORIJINAL baslangic gorselinden k2e ile tek geciste cizilir, parca o kareyle biter (FLF).
# 2026-11-14 denemeleri: zincirleme (kareden kare) teni bozuyor; "amateur photo, sharp focus" benek basiyor; "freckles"/"choker"
# gibi kelimeler o seyi abartip ekletiyor; somut mekan tarifi odayi sabitliyor; 1 MP k2e RAM'i bitiriyor (Wan zaten 0.38 MP).
ANAHTAR_MODELLER = ("k2e", "k2e_poz", "k2e_genel")
ANAHTAR_MP = 0.6
ANAHTAR_ISTEM = ("Keep the person's identity exactly the way it is: the same face, eyes, hair and body as in the image, with the same "
                 "smooth natural skin as in the image. Keep the same clothes and exactly the same place, furniture and light as in the image{sabit}. "
                 "Do not add any objects, accessories, jewelry, people or windows that are not in the image. Same camera distance and angle as "
                 "in the image. Photorealistic photo. Change only the pose a little: {poz}")


def keyframe_prompt(sabit, end, action):
    """bitis bos ise parcanin hareketinden: 'the pose at the end of this motion'."""
    poz = (end or "").strip() or f"the pose the person has at the end of this motion: {action.strip()}"
    sabit = (sabit or "").strip().rstrip(".")
    return ANAHTAR_ISTEM.format(sabit=f" ({sabit})" if sabit else "", poz=poz)


def generate_keyframe(image_bytes, prompt, model="k2e", seed=None, log=print):
    """Baslangic gorselinden tek bitis karesi (ANAHTAR_MP); PNG baytlarini dondurur."""
    ts = time.strftime("%Y%m%d-%H%M%S")
    seed = random.randint(0, 2**48) if seed is None else seed
    wf = krea2edit_wf(upload_image_file(image_bytes, f"anahtar_{ts}.png", "girdi"), prompt, seed, model, mp=ANAHTAR_MP)
    wf["8"] = {"class_type": "SaveImage", "inputs": {"images": ["7", 0], "filename_prefix": f"anahtar/{ts}"}}
    log(f"Anahtar kare ({model}): {prompt}")
    start = time.time()
    output = submit_and_wait(wf)
    log(f"   bitti, {int(time.time() - start)} sn")
    return download_file(output["8"]["images"][0])


# videodaki hareketi gorseldeki kisiye aktarir; pencereler oncekinin son karesinden devam eder (1 kare ortusur).
# RX 9070 XT'de 0.3 MP x 81 kare hipErrorLaunchFailure veriyor (GPU'yu kilitliyor), 41 kare calisiyor.


# ---------- buyutme (ESRGAN, kare kare) ----------
# model 4x buyutur, sonuc yarıya indirilir: 2x ve daha keskin. Video parca parca islenir ki 4x kareler RAM'i doldurmasin.
BUYUT_GORSEL = "4x-UltraSharpV2.safetensors"
BUYUT_VIDEO = "4x-UltraSharpV2_Lite.safetensors"
BUYUT_PARCA = 32


def upscale_workflow(model, source, scale=2):
    """olcek 4: modelin 4x ciktisi oldugu gibi (kucultme yok); 2: 4x sonra yariya."""
    return {
        "u": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": model}},
        "b": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["u", 0], "image": source}},
        "y": {"class_type": "ImageScaleBy", "inputs": {"image": ["b", 0], "upscale_method": "lanczos", "scale_by": scale / 4}},
    }


def upscale_image(image_bytes, log=print, scale=2):
    """Gorseli 2x (varsayilan) ya da 4x buyutur, output/buyut altina kaydeder; cikti bilgisini dondurur.
    4x ve 2x kalite karsilastirmasi icin deneysel ayar."""
    ts = time.strftime("%Y%m%d-%H%M%S")
    wf = upscale_workflow(BUYUT_GORSEL, ["g", 0], scale)
    if scale == 4:
        wf["k_kaynak"] = ["b", 0]
    wf["g"] = {"class_type": "LoadImage", "inputs": {"image": upload_image_file(image_bytes, f"buyut_{ts}.png", "uretilen")}}
    wf["k"] = {"class_type": "SaveImage", "inputs": {"images": wf.pop("k_kaynak", ["y", 0]), "filename_prefix": f"buyut/{ts}_{scale}x"}}
    if scale == 4:
        del wf["y"]
    log(f"Gorsel buyutuluyor ({scale}x)...")
    start = time.time()
    output = submit_and_wait(wf)
    log(f"   bitti, {int(time.time() - start)} sn")
    return output["k"]["images"][0]


def upscale_video(video, log=print, on_progress=lambda i, n: None):
    """Videoyu 2x buyutur: <ad>_2x.mp4 yanina yazilir, ses korunur. parca(i, n) her parca baslarken cagrilir."""
    frame = int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries", "stream=nb_read_frames",
                               "-of", "default=nw=1:nk=1", str(video)], capture_output=True, text=True, check=True).stdout.strip())
    fps = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate", "-of", "default=nw=1:nk=1", str(video)],
                         capture_output=True, text=True, check=True).stdout.strip()
    target = video.parent / f"{video.stem}_2x.mp4"
    gecici = Path(tempfile.mkdtemp(prefix="zincir_buyut_"))  # output disinda: galeri karelere kapak cikarirken dosyalari kilitliyordu
    count = math.ceil(frame / BUYUT_PARCA)
    start = time.time()
    for i in range(count):
        log(f"Video buyutuluyor (2x): parca {i + 1}/{count}")
        on_progress(i + 1, count)
        wf = upscale_workflow(BUYUT_VIDEO, ["v", 0])
        wf["v"] = {"class_type": "VHS_LoadVideoPath", "inputs": {"video": str(video), "force_rate": 0, "custom_width": 0, "custom_height": 0,
                                                                "frame_load_cap": BUYUT_PARCA, "skip_first_frames": i * BUYUT_PARCA, "select_every_nth": 1}}
        wf["k"] = {"class_type": "PreviewImage", "inputs": {"images": ["y", 0]}}  # ComfyUI temp'ine yazar, galeriye dusmez
        for j, b in enumerate(submit_and_wait(wf)["k"]["images"]):
            (gecici / f"{i * BUYUT_PARCA + j:05d}.png").write_bytes(download_file(b))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", fps, "-i", str(gecici / "%05d.png"), "-i", str(video),
                    "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "copy", "-shortest", str(target)], check=True)
    shutil.rmtree(gecici)
    log(f"   bitti, {int(time.time() - start)} sn")
    return target


RIFE_PARCA = 32  # telefon videolari uzun ve buyuk: hepsi birden RAM'e sigmaz


def interpolate_video_frames(video, log=print, on_progress=lambda i, n: None):
    """Videoya RIFE ile ara kare ekler, 60 fps'i gecen en kucuk katina cikarir: <ad>_<fps>fps.mp4 yanina yazilir, ses korunur.
    parca(i, n) her parca baslarken cagrilir."""
    # telefon videolarinda paket sayisi ve r_frame_rate yaniltir (292 paketten 265 kare cozulebiliyor):
    # cozulen kare sayisi ve suresi esas, yoksa son parca bos kalir ve ses kayar
    akis = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries", "stream=nb_read_frames,duration",
                                      "-of", "json", str(video)], capture_output=True, text=True, check=True).stdout)["streams"][0]
    frame = int(akis["nb_read_frames"])
    kaynak_fps = frame / float(akis["duration"])
    carpan = max(2, math.ceil(60 / kaynak_fps))
    fps = kaynak_fps * carpan
    target = video.parent / f"{video.stem}_{round(fps)}fps.mp4"
    gecici = Path(tempfile.mkdtemp(prefix="zincir_rife_"))
    count = math.ceil((frame - 1) / RIFE_PARCA)
    start, no = time.time(), 0
    for i in range(count):
        log(f"Ara kareler ({round(fps)} fps): parca {i + 1}/{count}")
        on_progress(i + 1, count)
        # parcalar bir kare ust uste biner ki aralarindaki gecis de ara kare alsin; ortak kare ikinci kez yazilmaz
        wf = {
            "v": {"class_type": "VHS_LoadVideoPath", "inputs": {"video": str(video), "force_rate": 0, "custom_width": 0, "custom_height": 0,
                                                               "frame_load_cap": RIFE_PARCA + 1, "skip_first_frames": i * RIFE_PARCA, "select_every_nth": 1}},
            "m": {"class_type": "FrameInterpolationModelLoader", "inputs": {"model_name": "rife_v4.26.safetensors"}},
            "r": {"class_type": "FrameInterpolate", "inputs": {"interp_model": ["m", 0], "images": ["v", 0], "multiplier": carpan}},
            "k": {"class_type": "PreviewImage", "inputs": {"images": ["r", 0]}},
        }
        for b in submit_and_wait(wf)["k"]["images"][1 if i else 0:]:
            (gecici / f"{no:06d}.png").write_bytes(download_file(b))
            no += 1
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", f"{fps:.4f}", "-i", str(gecici / "%06d.png"), "-i", str(video),
                    "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "copy", "-shortest", str(target)], check=True)
    shutil.rmtree(gecici)
    log(f"   bitti, {int(time.time() - start)} sn")
    return target


# 3D SBS: ComfyUI disinda iw3 (nunif) ile; ayrintilar ve AMD tuzaklari comfyui-wan.md "3D SBS"
IW3_KOK = Path(os.environ.get("STUDIO_IW3_ROOT") or Path.home() / "nunif").expanduser().resolve()
IW3_PYTHON = IW3_KOK / "venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
VR_KLASOR = OUTPUT / "vr"  # iw3-player'in --root'u da burasi


def make_side_by_side_video(video, log=print, on_progress=lambda i, n: None):
    """Videoyu VR icin Full SBS 3D'ye cevirir: output/vr/<ad>_LRF_Full_SBS.mp4 (dosya adindaki etiketi VR oynaticilar taniyor).
    parca(i, n) kare ilerlemesiyle cagrilir. SBS'in yolunu dondurur. (2.5D icin RGBD adimi 2026-11-25'te kaldirildi.)"""
    VR_KLASOR.mkdir(exist_ok=True)
    target = VR_KLASOR / f"{video.stem}_LRF_Full_SBS.mp4"
    if target.exists():
        log(f"3D SBS zaten var: {target.name}")
    else:
        log(f"3D SBS: {video.name} (derinlik Distill_Any_S)")
        _iw3(video, target, ["--method", "mlbw_l2_inpaint", "--batch-size", "4"], log, on_progress)
    return target


def _iw3(input_file, target, option, log, on_progress=lambda i, n: None, video=True):
    """iw3'u ayni derinlik modeliyle calistirir; cikti once output disinda yazilir
    (galeri yarim dosyadan kapak cikarmaya calisiyordu: "moov atom not found"), bitince hedefe tasinir."""
    gecici = Path(tempfile.mkdtemp(prefix="zincir_sbs_")) / target.name
    ortam = dict(os.environ)
    for k in ("PYTORCH_CUDA_ALLOC_CONF", "PYTORCH_ALLOC_CONF"):  # GPU baslarken 18-37 GB RAM yiyor
        ortam.pop(k, None)
    komut = [str(IW3_PYTHON), "-m", "iw3", "-i", str(input_file), "-o", str(gecici), "--depth-model", "Distill_Any_S", *option, "--yes"]
    if video:
        komut += ["--ema-normalize", "--max-fps", "240"]
    start = time.time()
    p = subprocess.Popen(komut, cwd=IW3_KOK, env=ortam, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    oku = {"son": [], "bitti": not video}  # gorselde kare ilerlemesi yok: dosya yazilip durulunca biter
    okuyucu = threading.Thread(target=_read_side_by_side_settings, args=(p, oku, on_progress, log), daemon=True)
    okuyucu.start()
    # is bitince ROCm'da Python kapanmadan asili kalabiliyor: son kare islendi ve dosya 10 sn (gorselde 3) buyumediyse sureci kapat
    previous, durgun = -1, 0
    while p.poll() is None:
        time.sleep(1)
        if oku["bitti"] and gecici.exists():
            size = gecici.stat().st_size
            durgun = durgun + 1 if size == previous else 0
            previous = size
            if durgun >= (10 if video else 3):
                p.kill()
                break
    p.wait()
    okuyucu.join(timeout=5)
    tamam = oku["bitti"] and gecici.exists()
    if tamam:
        shutil.move(gecici, target)
    shutil.rmtree(gecici.parent, ignore_errors=True)
    if not tamam:
        hatalar = [s for s in oku["son"] if "Error" in s]
        raise RuntimeError("iw3 başarısız: " + (hatalar or oku["son"] or ["iw3 çıktı vermedi"])[-1])
    log(f"   bitti, {int(time.time() - start)} sn")
    return target


def _read_side_by_side_settings(p, read, on_progress, log):
    """iw3'un stderr'ini okur: tqdm'in \\r'li kare ilerlemesini parca'ya verir, son satirlari hata mesaji icin tutar."""
    tampon, son_log = b"", 0
    while blok := p.stderr.read1(4096):
        tampon += blok
        *lines, tampon = re.split(rb"[\r\n]", tampon)
        for s in lines:
            s = s.decode("utf-8", "replace").strip()
            if m := re.search(r"(\d+)/(\d+) \[", s):
                i, n = int(m[1]), int(m[2])
                on_progress(i, n)
                if i == n:
                    read["bitti"] = True
                if i == n or time.time() - son_log > 10:  # log paneli her kareyle dolmasin
                    log(f"   kare {i}/{n}")
                    son_log = time.time()
            elif s:
                read["son"] = (read["son"] + [s])[-30:]


def main():
    ap = argparse.ArgumentParser(description="Zincirleme Wan 2.2 I2V")
    ap.add_argument("senaryo")
    ap.add_argument("--workflow", help="API formatinda workflow json (vermezsen ComfyUI gecmisindeki son I2V)")
    ap.add_argument("--parca-sn", type=float, default=5.0, help="her parcanin suresi (varsayilan 5)")
    ap.add_argument("--renk", type=float, default=0.5, help="renk esitleme gucu 0-1 (0 = kapali)")
    ap.add_argument("--netlik", type=float, default=0, help="gecis karesi netlik esitleme gucu 0-1; 2026-11-14 A/B: yuzde hale ve sert doku yapiyor, arayuzden kaldirildi")
    ap.add_argument("--model", choices=MODELLER, default="wan", help="wan = workflow oldugu gibi, acik = Wan + sansursuz LightX2V LoRA")
    ap.add_argument("--mp", type=float, help="goruntu boyutu, megapiksel (0.15 taslak, 0.38 normal 832x480)")
    ap.add_argument("--crf", type=int, default=16, help="son mp4 kalitesi (dusuk = iyi)")
    ap.add_argument("--klasor", help="calisma klasoru (varsayilan: senaryonun yaninda zincir_<ad>)")
    ap.add_argument("--kuru", action="store_true", help="sadece plani yazdir, ComfyUI'a baglanma")
    ap.add_argument("--cevirme", action="store_true", help="hareket satirlarini oldugu gibi gonder")
    ap.add_argument("--ses", metavar="TARIF", help="bitince ses ekle; Ingilizce tarif, ornek \"man snoring, quiet room\" ('' = model secsin)")
    ap.add_argument("--ses-model", choices=SES_MODELLER, default="mmaudio", help="mmaudio = genel, mmaudio_nsfw = NSFW sesler")
    a = ap.parse_args()

    sabit, duration, image, lines = read_scenario(a.senaryo)
    durations = segment_durations(duration or a.parca_sn * max(lines), a.parca_sn)
    count = len(durations)
    hareketler = segment_actions(lines, count)

    print(f"{count} parca, toplam {sum(durations):g} sn  (~{count * 4.5:.0f} dk tahmini)")
    print(f"SABIT: {sabit or '(workflow ne diyorsa)'}")
    for i, h in enumerate(hareketler, 1):
        print(f"  {i:2d}: {h}")
    if a.kuru:
        return

    folder = Path(a.klasor) if a.klasor else Path(a.senaryo).resolve().parent / f"zincir_{Path(a.senaryo).stem}"
    folder.mkdir(parents=True, exist_ok=True)
    start_watchdog_process()
    if not a.cevirme:
        hareketler = approve_prompts(hareketler, folder)
    taban = read_workflow_file(a.workflow) if a.workflow else None
    ilk_png = Path(image).read_bytes() if image else None
    generate_pipeline(folder, hareketler, sabit, durations, ilk_png, taban, a.renk, a.crf, model=a.model, mp=a.mp, netlik=a.netlik)
    if a.ses is not None:
        add_pipeline_audio(folder, hareketler, sabit, [a.ses] * count, model_fps(a.model), a.ses_model)
    print("Daha akici istersen bu mp4'u RIFE workflow'una ver.")


if __name__ == "__main__":
    main()

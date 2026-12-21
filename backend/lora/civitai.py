"""LoRA kart gorselleri icin Civitai'den onizleme (2026-12-10, A1111 Civitai Helper gibi).
Gorselsiz her LoRA'nin SHA256'si Civitai'de aranir; bulunursa ilk gorseli models/loras/<ad>.preview.jpg olur.
Civitai'ye yalniz hash gider. Kendi egittigimiz LoRA'lar orada yok: "bulunamadi" doner.
Hash'ler buyuk dosyalarda yavas, (boyut, mtime) degismedikce user/zincir_lora_hash.json'dan okunur."""
from core.compatibility import legacy_parameters
import asyncio
import hashlib
import io
import json

import aiohttp
from aiohttp import web
from PIL import Image

from generation import engine as pipeline_engine
from media.gallery import lora_preview_file
from lora.catalog import list_image_loras
from lora.paths import lora_files
from core.state import error_response

HASHLER = pipeline_engine.KOK / "user" / "zincir_lora_hash.json"
CIVITAI = "https://civitai.com/api/v1/model-versions/by-hash/"
BOYUT = 768  # onizlemenin uzun kenari; kart kapagi zaten 320 px'e iner
civitai_kilit = asyncio.Lock()  # iki tik ayni anda iki tarama baslatmasin


def lora_hash(file):
    path = lora_files()[file]
    st = path.stat()
    record_data = json.loads(HASHLER.read_text(encoding="utf-8")) if HASHLER.exists() else {}
    k = record_data.get(file)
    if k and k["boyut"] == st.st_size and k["mtime"] == st.st_mtime_ns:
        return k["sha256"]
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while part := f.read(8 << 20):
            h.update(part)
    record_data[file] = {"boyut": st.st_size, "mtime": st.st_mtime_ns, "sha256": h.hexdigest()}
    HASHLER.write_text(json.dumps(record_data, indent=1), encoding="utf-8")
    return h.hexdigest()


@legacy_parameters(ad="name")
def write_preview(name, data):
    g = Image.open(io.BytesIO(data)).convert("RGB")
    g.thumbnail((BOYUT, BOYUT))
    g.save(lora_files()[f"{name}.safetensors"].with_suffix(".preview.jpg"), quality=88)


async def fetch_civitai_preview(oturum, l):
    """"bulundu" | "bulunamadi" | "gorsel yok"; ag/sunucu hatasi istisna olarak yukari cikar."""
    sha = await asyncio.to_thread(lora_hash, l["dosya"])
    async with oturum.get(CIVITAI + sha) as r:
        if r.status == 404:
            return "bulunamadi"
        r.raise_for_status()
        surum = await r.json()
    image = next((g for g in surum.get("images") or [] if g.get("type") == "image" and g.get("url")), None)
    if not image:
        return "gorsel yok"
    url = image["url"].replace("original=true", f"width={BOYUT}")
    async with oturum.get(url) as r:
        r.raise_for_status()
        data = await r.read()
    await asyncio.to_thread(write_preview, l["ad"], data)
    return "bulundu"


async def fetch_lora_previews(request):
    """Gorselsiz Krea LoRA'lari icin Civitai'den onizleme indirir: {bulundu: [ad], bulunamadi: [ad], hata: [ad: mesaj]}."""
    if civitai_kilit.locked():
        return error_response("Civitai taraması zaten sürüyor.", 409)
    async with civitai_kilit:
        loras = [l for l in await asyncio.to_thread(list_image_loras) if not lora_preview_file(l["ad"])]
        result = {"bulundu": [], "bulunamadi": [], "hata": []}
        timestamp = aiohttp.ClientTimeout(total=60)
        async with aiohttp.ClientSession(timeout=timestamp, headers={"User-Agent": "zincir/1.0"}) as oturum:
            for l in loras:
                try:
                    status = await fetch_civitai_preview(oturum, l)
                except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError) as e:
                    result["hata"].append(f"{l['ad']}: {str(e)[:120] or type(e).__name__}")
                    continue
                result["bulundu" if status == "bulundu" else "bulunamadi"].append(l["ad"])
    return web.json_response(result)

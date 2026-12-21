"""Video upload, frame extraction, and photo links."""
import asyncio
import re
import shutil
import uuid
from pathlib import Path

from aiohttp import web

from core import state as runtime_state
from media import video as va

w = None  # studio_server modulu (kur verir)
KLASOR = va.KOK / "user" / "video_elif"
TUT = 12
ONIZLEME_SN = 600  # 10 dk'dan uzunu kesilir (onizleme yapimi uzar, ham dosya diskte kalir)


def _work_directory(kimlik, file="analiz.json"):
    """dosya None: klasorde bir video olmasi yeter (parca yolunda onizleme.mp4 yok)."""
    if not re.fullmatch(r"[0-9a-f]{10}", kimlik or ""):
        raise web.HTTPBadRequest(text="Geçersiz video kimliği.")
    k = KLASOR / kimlik
    if not (k / file).exists() if file else not any(k.glob("*.mp4")):
        raise web.HTTPNotFound(text="Video bulunamadı; yeniden yükle.")
    return k


def _source_path(k):
    return next((p for p in k.glob("ham.*")), None)


def _clean_workspace():
    eskiler = sorted((p for p in KLASOR.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime, reverse=True)[TUT:]
    for p in eskiler:
        shutil.rmtree(p, ignore_errors=True)


async def upload_request(req):
    """Tum video: orijinal saklanir (kare ekleme ondan), onizleme kaynagin kare hiziyla yapilir (kare kare gezilebilsin)."""
    KLASOR.mkdir(parents=True, exist_ok=True)
    kimlik = uuid.uuid4().hex[:10]
    k = KLASOR / kimlik
    k.mkdir()
    try:
        try:
            alan = await (await req.multipart()).next()
        except AssertionError:  # multipart olmayan istek
            alan = None
        if alan is None or alan.name != "video" or not alan.filename:
            raise ValueError("Video ya da GIF seçilmedi.")
        raw = k / ("ham" + (re.sub(r"[^.a-z0-9]", "", Path(alan.filename).suffix.lower())[:6] or ".mp4"))
        with raw.open("wb") as f:
            while part := await alan.read_chunk(2**20):
                f.write(part)
        oniz = await asyncio.to_thread(va.normalize_video, raw, k / "onizleme.mp4", 0.0, ONIZLEME_SN, 720, None)
        duration, fps = await asyncio.to_thread(va.video_info, oniz)
    except (ValueError, RuntimeError) as e:
        shutil.rmtree(k, ignore_errors=True)
        return w.error_response(str(e))
    await asyncio.to_thread(_clean_workspace)
    runtime_state.write_log(f"Video yüklendi: {duration} sn, {fps} fps ({kimlik})")
    return web.json_response({"id": kimlik, "sure": duration, "fps": fps})


async def video_request(req):
    kind = "normal" if req.query.get("tur") == "normal" else "onizleme"
    k = _work_directory(req.query.get("id"), f"{kind}.mp4")
    return web.FileResponse(k / f"{kind}.mp4", headers={"Cache-Control": "no-cache"})


async def frame_request(req):
    kind = req.query.get("tur") if req.query.get("tur") in ("ham", "normal") else "onizleme"
    k = _work_directory(req.query.get("id"), None)
    source = _source_path(k) if kind == "ham" else k / f"{kind}.mp4"
    if not source or not source.exists():  # ham ya da aralik yoksa onizlemeden; parca yolunda onizleme yok
        source = next(p for p in (k / "onizleme.mp4", k / "normal.mp4") if p.exists())
    try:
        t = float(req.query.get("t") or 0)
        en = min(4096, max(256, int(req.query.get("en") or (4096 if kind == "ham" else 1024))))
    except ValueError:
        return w.error_response("Geçersiz zaman.")
    try:
        jpg = await asyncio.to_thread(va.frame_jpeg, source, t, en, 2 if kind == "ham" else 4)
    except RuntimeError as e:
        return w.error_response(str(e), 422)
    return web.Response(body=jpg, content_type="image/jpeg", headers={"Cache-Control": "max-age=3600"})


# ---------- Fotograftan: linkten gorsel/video (2026-12-02) ----------
# Tarayici baska siteden dosya cekemez (CORS); sunucu indirir, sayfa File yapip fotoEkle'ye verir (video kare seciciye duser).
# Dogrudan dosya linki ya da og:image / og:video meta etiketi olan sayfa (cogu paylasim sayfasi). Giris isteyen siteler olmaz.
LINK_EN_COK = 200 * 2**20
LINK_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}
LINK_UZANTI = re.compile(r"\.(jpe?g|png|webp|gif|bmp|avif|mp4|mov|webm|mkv|m4v)(?:$|[?#])", re.I)
OG = re.compile(r"""<meta[^>]+(?:property|name)=["'](og:video(?::secure_url|:url)?|og:image(?::secure_url|:url)?|twitter:image)["'][^>]*>""", re.I)
OG_ICERIK = re.compile(r"""content=["']([^"']+)["']""", re.I)


def open_graph_link(html, base):
    """Sayfadaki og:video, yoksa og:image / twitter:image adresi (goreli ise tabana gore); yoksa None."""
    from html import unescape
    from urllib.parse import urljoin
    bulunan = {}
    for m in OG.finditer(html):
        c = OG_ICERIK.search(m.group(0))
        if c:
            bulunan.setdefault(":".join(m.group(1).lower().split(":")[:2]), unescape(c.group(1)))  # og:video:secure_url -> og:video
    adres = bulunan.get("og:video") or bulunan.get("og:image") or bulunan.get("twitter:image")
    return urljoin(base, adres) if adres else None


async def photo_link_request(req):
    """GET ?url=: linkteki gorsel/videonun kendisi (Content-Type ile), X-Dosya basliginda dosya adi."""
    from urllib.parse import unquote, urlsplit
    from aiohttp import ClientError, ClientSession, ClientTimeout
    url = (req.query.get("url") or "").strip()
    if not re.match(r"https?://", url, re.I):
        return w.error_response("Link http:// ya da https:// ile başlamalı.")
    try:
        async with ClientSession(timeout=ClientTimeout(total=180, sock_read=60), headers=LINK_UA) as s:
            for _ in range(2):  # sayfa linkiyse bir kez og: adresine gidilir
                async with s.get(url) as r:
                    if r.status >= 400:
                        return w.error_response(f"Link açılamadı ({r.status}).")
                    kind = r.content_type or ""
                    medya = kind.startswith(("image/", "video/")) or (kind in ("application/octet-stream", "binary/octet-stream") and LINK_UZANTI.search(str(r.url)))
                    if not medya:
                        if "html" not in kind:
                            return w.error_response(f"Linkte görsel ya da video yok ({kind or 'tür bilinmiyor'}).")
                        sonraki = open_graph_link((await r.content.read(2 * 2**20)).decode(r.charset or "utf-8", "replace"), str(r.url))
                        if not sonraki:
                            return w.error_response("Bu sayfada görsel/video bulunamadı; görsele sağ tıklayıp 'Resim adresini kopyala' ile doğrudan linkini ver.")
                        url = sonraki
                        continue
                    if (r.content_length or 0) > LINK_EN_COK:
                        return w.error_response(f"Dosya çok büyük (en çok {LINK_EN_COK // 2**20} MB).")
                    parts = []
                    toplam = 0
                    async for p in r.content.iter_chunked(1 << 20):
                        toplam += len(p)
                        if toplam > LINK_EN_COK:
                            return w.error_response(f"Dosya çok büyük (en çok {LINK_EN_COK // 2**20} MB).")
                        parts.append(p)
                    if kind in ("application/octet-stream", "binary/octet-stream"):
                        uz = LINK_UZANTI.search(str(r.url)).group(1).lower()
                        kind = ("video/" if uz in ("mp4", "mov", "webm", "mkv", "m4v") else "image/") + {"jpg": "jpeg", "mov": "quicktime", "m4v": "mp4"}.get(uz, uz)
                    name = re.sub(r"[^\w.\-]+", "_", unquote(urlsplit(str(r.url)).path.rsplit("/", 1)[-1]))[:80] or "link"
                    return web.Response(body=b"".join(parts), content_type=kind, headers={"X-Dosya": name, "Cache-Control": "no-store"})
            return w.error_response("Bu sayfada görsel/video bulunamadı.")
    except (ClientError, asyncio.TimeoutError, UnicodeError, ValueError) as e:
        return w.error_response(f"Link indirilemedi: {str(e) or type(e).__name__}")


def register_routes(app, module):
    global w
    w = module
    app.add_routes([
        web.get("/api/foto_link", photo_link_request),
        web.post("/api/video_elif/yukle", upload_request),
        web.get("/api/video_elif/video", video_request),
        web.get("/api/video_elif/kare", frame_request),
    ])

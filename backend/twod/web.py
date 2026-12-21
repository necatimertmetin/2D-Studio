"""2D v2 web araclari: web_search, open_page, image_search. Her turda sabit limitler var (eski arac modu
baglam dolana kadar ariyordu). Arama ve sayfa okuma eski twod_tools'taki guvenli yardimcilari kullanir
(yalniz herkese acik http/https, yerel aga erisim yok)."""
import asyncio
import io
import json
import os
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from twod import web_helpers as twod_tools
from PIL import Image
from core.state import write_log

# Tur basina limitler
LIMITS = {"web_search": 3, "open_page": 2, "image_search": 1}
MAX_RESULT_CHARS = 3000
MAX_RESULTS = 5
MAX_IMAGE_CARDS = 6


def definitions():
    return [
        {"type": "function", "function": {
            "name": "web_search",
            "description": f"Search the public web. At most {LIMITS['web_search']} searches per message. Short, precise English "
                           "keyword queries work best, not whole sentences.",
            "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
        }},
        {"type": "function", "function": {
            "name": "open_page",
            "description": f"Read the text of one public web page from the results. At most {LIMITS['open_page']} pages per message.",
            "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]},
        }},
        {"type": "function", "function": {
            "name": "image_search",
            "description": "Find real photos to use as visual references; you get previews to look at. Once per message: one main "
                           "query and up to two related queries. Search like a photographer or art director would: short "
                           "English queries built from nouns, the way real photo titles are worded (for example 'penthouse "
                           "living room dusk' rather than a long sentence). Words like cinematic, aesthetic or 4k pull in AI "
                           "art and wallpapers; add -ai -wallpaper when that is a risk. Point the related queries in different "
                           "directions (the space, the light, a detail) instead of rewording the same search.",
            "parameters": {"type": "object", "properties": {
                "query": {"type": "string"},
                "related_queries": {"type": "array", "items": {"type": "string"}, "maxItems": 2},
            }, "required": ["query"]},
        }},
    ]


def limit_error(name, used):
    """Limit dolduysa modele donecek metin, yoksa None."""
    if used.get(name, 0) >= LIMITS[name]:
        return f"Limit reached: no more {name} for this message. Answer with what you have."
    return None


def _shorten(text):
    return text if len(text) <= MAX_RESULT_CHARS else text[:MAX_RESULT_CHARS] + " …(cut)"


# Yerel SearXNG (2026-12-10): DuckDuckGo html bot dogrulamasina dusuyordu. Kurulum: ~/searxng (git klonu + .venv,
# ayar settings_local.yml, yalniz 127.0.0.1:8888). Kapaliysa ilk aramada arka planda acilir.
SEARXNG_DIR = Path(os.environ.get("ZINCIR_SEARXNG", Path.home() / "searxng"))
SEARXNG_URL = "http://127.0.0.1:8888"
SEARXNG_START_WAIT = 25
_searxng_process = None


def _searxng_query(query):
    url = f"{SEARXNG_URL}/search?" + urllib.parse.urlencode({"q": query, "format": "json"})
    with urllib.request.urlopen(url, timeout=20) as response:  # noqa: S310 - sabit yerel adres
        return json.loads(response.read().decode("utf-8"))


def _start_searxng():
    global _searxng_process
    python = SEARXNG_DIR / ".venv" / "Scripts" / "python.exe"
    if not python.exists():
        raise RuntimeError(f"SearXNG kurulu değil ({SEARXNG_DIR}).")
    if _searxng_process is None or _searxng_process.poll() is not None:
        write_log("2D: SearXNG başlatılıyor")
        env = {**os.environ, "SEARXNG_SETTINGS_PATH": str(SEARXNG_DIR / "settings_local.yml")}
        log = open(SEARXNG_DIR / "run.log", "ab")  # noqa: SIM115 - surec acik kaldikca acik
        _searxng_process = subprocess.Popen(
            [str(python), "-m", "searx.webapp"], cwd=SEARXNG_DIR, env=env, stdout=log, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )


def _searxng_search(query):
    """SearXNG'den sonuc listesi; kapaliysa acar ve hazir olmasini bekler."""
    try:
        return _searxng_query(query)
    except (urllib.error.URLError, ConnectionError, TimeoutError):
        _start_searxng()
    deadline = time.monotonic() + SEARXNG_START_WAIT
    while True:
        time.sleep(1.5)
        try:
            return _searxng_query(query)
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            if time.monotonic() > deadline:
                raise RuntimeError("SearXNG açılamadı; ~/searxng/run.log'a bak.") from None


async def web_search(args):
    query = " ".join(str(args.get("query") or "").split())[:300]
    if not query:
        return "Error: empty query.", None
    data = await asyncio.to_thread(_searxng_search, query)
    results = [r for r in data.get("results", []) if str(r.get("url", "")).startswith(("http://", "https://"))]
    if not results:
        return f"No results for {query!r}.", None
    lines = []
    for r in results[:MAX_RESULTS]:
        snippet = " ".join(str(r.get("content") or "").split())[:200]
        lines.append(f"- {r.get('title') or r['url']} — {r['url']}" + (f"\n  {snippet}" if snippet else ""))
    return _shorten(f"Results for {query!r}:\n" + "\n".join(lines)), None


def _page_text(data, mime):
    if "html" not in mime:
        return data.decode("utf-8", "replace")
    parser = twod_tools._PageText()
    parser.feed(data.decode("utf-8", "replace"))
    return "\n".join(parser.parts)


async def open_page(args):
    url, data, mime = await asyncio.to_thread(twod_tools._get, str(args.get("url") or "")[:2000], 1_000_000)
    return _shorten(f"URL: {url}\n" + _page_text(data, mime)), None


RESULT_THUMB_SIZE = 512
RESULT_THUMB_LIMIT = 1_500_000


def _result_thumbnail(url):
    """Arama sonucunun kucuk onizlemesi (Bing thumbnail); model gorsun diye. Alinamazsa None."""
    try:
        _, data, _ = twod_tools._get(url, RESULT_THUMB_LIMIT)
        with Image.open(io.BytesIO(data)) as image:
            image = image.convert("RGB")
            image.thumbnail((RESULT_THUMB_SIZE, RESULT_THUMB_SIZE))
            buffer = io.BytesIO()
            image.save(buffer, "JPEG", quality=80)
            return buffer.getvalue()
    except (OSError, ValueError, urllib.error.URLError, TimeoutError):
        return None


async def image_search(args, turn):
    queries = twod_tools._unique_queries(args)
    cards = await asyncio.to_thread(twod_tools._image_search, queries)
    cards = cards[:MAX_IMAGE_CARDS]
    listing = "\n".join(
        f"{i}. {c.get('title') or 'untitled'} ({urllib.parse.urlsplit(c.get('url') or '').hostname or '?'})"
        for i, c in enumerate(cards, 1)
    )
    # Gorebilen model onizlemeleri gorur ve cevabina [[image N]] ile yerlestirir (ChatGPT tarzi, 2026-12-10).
    # Goremeyen model yalniz basliklari alir; gormus gibi secim yapmasin.
    if turn and turn.get("can_see"):
        thumbs = await asyncio.gather(*(asyncio.to_thread(_result_thumbnail, c.get("image") or "") for c in cards))
        seen = [i for i, data in enumerate(thumbs, 1) if data]
        for i, data in enumerate(thumbs, 1):
            if data:
                turn["images"].append((f"Image result {i}", data))
        guide = (
            f"Found {len(cards)} image(s); previews of {', '.join(map(str, seen)) or 'none'} follow as images. "
            "Study them and keep only the ones that really fit what the user asked. To show one in your reply, put "
            "[[image N]] on its own line, with what you see in it and what you like about it. "
            "Images you do not place are shown in a small gallery at the end. Never describe an image you have no preview of."
        )
    else:
        guide = (
            f"Found {len(cards)} image(s), shown to the user as a gallery. You only get their titles, not the pictures: "
            "do not describe, rate or pick favourites among them; let the user choose."
        )
    return _shorten(f"{guide}\n{listing}"), cards


async def run(name, args, used, turn=None):
    """(modele donecek metin, gorsel kartlari ya da None)."""
    if error := limit_error(name, used):
        return error, None
    used[name] = used.get(name, 0) + 1
    if name == "image_search":
        return await image_search(args, turn)
    handler = {"web_search": web_search, "open_page": open_page}[name]
    return await handler(args)

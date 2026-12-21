"""TwoD'nin uretim istekleri icin ortak yardimcilar."""
from core.compatibility import legacy_parameters
import math
import re
import secrets
import time

from aiohttp import ClientSession, ClientTimeout, ContentTypeError, FormData, web

from generation import engine as pipeline_engine
from core.state import PORT
from studio_transport import studio_url

H3_MP = 0.6  # varsayilan video cozunurlugu; 0.68 MP 8 sn commit sinirinda bekciye takiliyordu (the user, 2026-12-10)
_TRACKING_KEY = secrets.token_urlsafe(32)


def tracking_options(request):
    tracking = request.headers.get("X-TwoD-Job")
    if tracking is None:
        return {}
    if (request.remote not in ("127.0.0.1", "::1") or
            not secrets.compare_digest(request.headers.get("X-TwoD-Key", ""), _TRACKING_KEY)):
        raise web.HTTPForbidden()
    deadline = float(request.headers["X-TwoD-Deadline"])
    if not re.fullmatch(r"[0-9a-f]{32}", tracking) or not math.isfinite(deadline) or deadline <= time.time():
        raise web.HTTPBadRequest(text="Geçersiz veya süresi dolmuş görev.")
    return {"takip": tracking, "son_zaman": deadline}


def normalize_draft_ratio(g):
    """Gorselin en-boyuna en yakin zincir orani."""
    w, h = g.get("boyut") or (1, 1)
    return min(pipeline_engine.BOYUTLAR, key=lambda k: abs(math.log((pipeline_engine.BOYUTLAR[k][0] / pipeline_engine.BOYUTLAR[k][1]) / (w / h))))


def draft_tracking_requested(request):
    """Draft tracking is internal-only and never imposes a task deadline."""
    if request.headers.get("X-TwoD-Draft") != "1":
        return False
    if (request.remote not in ("127.0.0.1", "::1") or
            not secrets.compare_digest(request.headers.get("X-TwoD-Key", ""), _TRACKING_KEY)):
        raise web.HTTPForbidden()
    return True


@legacy_parameters(yol="path")
async def internal_draft_request(path, form=None, json_govde=None, tracking=None, deadline=None, draft_tracking=False):
    """Sayfanin kullandigi uca ayni bicimde istek: dogrulama, klasor, sira hepsi orada."""
    headers = {"X-TwoD-Job": tracking, "X-TwoD-Key": _TRACKING_KEY,
               "X-TwoD-Deadline": str(deadline)} if tracking else {}
    if draft_tracking:
        headers.update({"X-TwoD-Draft": "1", "X-TwoD-Key": _TRACKING_KEY})
    options = {"timeout": ClientTimeout(total=60)} if tracking else {}
    async with ClientSession(**options) as s, s.post(
        studio_url(path, port=PORT), data=form, json=json_govde, headers=headers
    ) as r:
        try:
            j = await r.json(content_type=None)
        except (ContentTypeError, ValueError) as e:
            raise RuntimeError(f"{path} HTTP {r.status}") from e
        if r.status != 200:
            raise RuntimeError(j.get("hata") or f"{path} {r.status}")
        return j


def draft_form(**alanlar):
    f = FormData()
    for k, v in alanlar.items():
        if isinstance(v, bytes):
            f.add_field(k, v, filename=f"{k}.png", content_type="image/png")
        elif v is not None:
            f.add_field(k, str(v))
    return f


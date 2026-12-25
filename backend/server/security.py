"""Local access is PC-only; LAN allows direct private-network access."""
import base64
import hmac
import ipaddress
import os
import secrets
import socket

from aiohttp import web

from generation import engine as pipeline_engine

KULLANICI = "zincir"
PAROLA_DOSYA = pipeline_engine.KOK / "user" / "zincir_parola.txt"  # degistirmek icin dosyayi duzenle, siteyi yeniden baslat
# Legacy explicit sharing remains compatible; old static-only mode fails closed.
ERISIM = os.environ.get("ZINCIR_ERISIM", "local").strip().lower()
LAN_MODE = ERISIM == "lan"
SADECE_EV = ERISIM not in {"lan", "public", "paylasim"}
LAN_NETWORKS = tuple(ipaddress.ip_network(network) for network in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
))
FORWARDED = ("Forwarded", "Via", "X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "X-Real-IP", "CF-Connecting-IP")
PC_NAME = socket.gethostname().lower()
LOCAL_NAMES = {"localhost", PC_NAME, f"{PC_NAME}.local"}


def parola():
    if not PAROLA_DOSYA.exists():
        PAROLA_DOSYA.write_text(secrets.token_urlsafe(9), encoding="utf-8")
    return PAROLA_DOSYA.read_text(encoding="utf-8").strip()


def _ip(req):
    ip = ipaddress.ip_address((req.remote or "0.0.0.0").split("%")[0])
    return ip.ipv4_mapped or ip if ip.version == 6 else ip


def _direct(req, ip):
    if any(name in req.headers for name in FORWARDED):
        return False
    authority = req.host.lower()
    host = (authority.split("]", 1)[0][1:] if authority.startswith("[") else authority.split(":", 1)[0]).rstrip(".")
    if ip.is_loopback:
        return host in LOCAL_NAMES or host in {"127.0.0.1", "::1"}
    local = req.transport.get_extra_info("sockname") if req.transport else None
    local_ip = ipaddress.ip_address(local[0].split("%", 1)[0]) if local else None
    if isinstance(local_ip, ipaddress.IPv6Address) and local_ip.ipv4_mapped:
        local_ip = local_ip.ipv4_mapped
    return bool(ip.is_private and local_ip and (host == str(local_ip) or host in LOCAL_NAMES))


def install_access_guard(app):
    beklenen = base64.b64encode(f"{KULLANICI}:{parola()}".encode()).decode()

    @web.middleware
    async def koruma(req, handler):
        ip = _ip(req)
        direct = _direct(req, ip)
        if direct and ip.is_loopback:
            return await handler(req)
        if SADECE_EV:
            raise web.HTTPForbidden(text="Studio is only available on this computer.")
        if LAN_MODE:
            if direct and any(ip in network for network in LAN_NETWORKS):
                return await handler(req)
            raise web.HTTPForbidden(text="Studio is only available on the local network.")
        gelen = req.headers.get("Authorization", "")
        if not (gelen.startswith("Basic ") and hmac.compare_digest(gelen[6:].strip(), beklenen)):
            raise web.HTTPUnauthorized(headers={"WWW-Authenticate": 'Basic realm="Zincir", charset="UTF-8"'})
        return await handler(req)

    app.middlewares.append(koruma)

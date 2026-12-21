"""TwoD'nin web araclari icin ortak yardimcilar."""
from concurrent.futures import ThreadPoolExecutor
import html.parser
import ipaddress
import json
import socket
import urllib.error
import urllib.parse
import urllib.request

MAX_IMAGE_QUERIES = 3
MAX_IMAGE_RESULTS = 6


class _PageText(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "svg"):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.parts.append(data.strip())


class _SearchResults(html.parser.HTMLParser):
    def __init__(self, images=False):
        super().__init__()
        self.images = images
        self.results = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag != "a":
            return
        if self.images and "iusc" in a.get("class", ""):
            try:
                x = json.loads(html.unescape(a.get("m", "{}")))
                url = x.get("murl")
                thumb = x.get("turl")
                page = x.get("purl")
                if url and thumb and page:
                    self.results.append({"title": x.get("t", "Image reference"), "url": page,
                                         "image": thumb, "image_url": url})
            except (ValueError, TypeError):
                pass
        elif not self.images and "result__a" in a.get("class", ""):
            href = a.get("href", "")
            parsed = urllib.parse.urlsplit(href)
            if parsed.hostname and parsed.hostname.endswith("duckduckgo.com"):
                href = urllib.parse.parse_qs(parsed.query).get("uddg", [href])[0]
            self.results.append({"url": href, "title": "", "snippet": ""})
            self.current = len(self.results) - 1

    def handle_endtag(self, tag):
        if tag == "a":
            self.current = None

    def handle_data(self, data):
        if self.current is not None and data.strip():
            self.results[self.current]["title"] += (" " if self.results[self.current]["title"] else "") + data.strip()


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _public_url(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
        raise ValueError("Yalnızca herkese açık http/https adresleri kullanılabilir.")
    try:
        ips = [ipaddress.ip_address(p.hostname)]
    except ValueError:
        ips = [ipaddress.ip_address(x[4][0]) for x in socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80))]
    if any(not ip.is_global for ip in ips):
        raise ValueError("Yerel ve özel ağ adreslerine erişim kapalı.")
    return p


def _get(url, limit=2_000_000):
    _public_url(url)
    opener = urllib.request.build_opener(_SafeRedirect())
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; TwoDLocal/1.0)"})
    with opener.open(req, timeout=20) as r:
        data = r.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Sayfa indirme sınırını aştı.")
        return r.geturl(), data, r.headers.get_content_type()


def _web_search(query, images=False):
    if images:
        # 2026-12-10: /images/search sorguyu yok sayip alakasiz (trend) gorsel donduruyor; async ucu dogru sonuc veriyor
        url = "https://www.bing.com/images/async?" + urllib.parse.urlencode({"q": query, "first": 0, "count": 20, "mmasync": 1})
    else:
        url = "https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": query})
    _, data, _ = _get(url)
    parser = _SearchResults(images)
    parser.feed(data.decode("utf-8", "replace"))
    results = parser.results[:8]
    if not results:
        raise RuntimeError("Arama sonuçları çözümlenemedi; arama sayfası biçimi değişmiş olabilir.")
    return results


def _image_search(queries):
    def search(query):
        try:
            return _web_search(query, images=True)
        except (OSError, urllib.error.URLError, TimeoutError, RuntimeError):
            return []

    with ThreadPoolExecutor(max_workers=len(queries)) as pool:
        raw_buckets = list(pool.map(search, queries[:MAX_IMAGE_QUERIES]))
    seen = set()
    buckets = []
    for query, results in zip(queries, raw_buckets):
        unique = []
        for result in results:
            key = str(result.get("image_url") or result.get("image") or result.get("url") or "").split("?", 1)[0].lower()
            if not key or key in seen:
                continue
            seen.add(key)
            unique.append({**result, "search_query": query})
        buckets.append(unique)

    selected = []
    while len(selected) < MAX_IMAGE_RESULTS and any(buckets):
        for bucket in buckets:
            if bucket and len(selected) < MAX_IMAGE_RESULTS:
                selected.append(bucket.pop(0))
    if not selected:
        raise RuntimeError("Görsel araması sonuç vermedi; daha belirgin bir konu veya stil deneyebilirsin.")
    return selected


def _unique_queries(args):
    queries = [args.get("query"), *(args.get("related_queries") or [])]
    clean, seen = [], set()
    for query in queries:
        query = " ".join(str(query or "").split())[:300]
        key = query.casefold()
        if query and key not in seen:
            clean.append(query)
            seen.add(key)
        if len(clean) == MAX_IMAGE_QUERIES:
            break
    if not clean:
        raise ValueError("Görsel araması için konu gerekli.")
    return clean

"""2D'ya giden mesaj listesini baglam butcesi icinde kurar.

Sistem metni + en yeni mesajdan geriye dogru sigan kadar gecmis. Son kullanici mesajina secili kutuphane
gorselleri eklenir. Ozet (pencereden tasanlar) sonraki adimda gelecek.
"""
import base64
import io

from PIL import Image, ImageOps

from media import references as reference_library

# Kaba token tahmini; Turkce/Ingilizce karisik metinde ~3 karakter bir token
CHARS_PER_TOKEN = 3.0
IMAGE_TOKENS = 700
MAX_IMAGES = 2
HISTORY_TOKENS = 3500
MAX_HISTORY_NOTE_CHARS = 600
THUMBNAIL_SIZE = 448


def estimate_tokens(text):
    return int(len(text) / CHARS_PER_TOKEN) + 4


def image_part(data):
    kind = "jpeg" if data[:2] == b"\xff\xd8" else "png"
    url = f"data:image/{kind};base64,{base64.b64encode(data).decode()}"
    return {"type": "image_url", "image_url": {"url": url}}


def video_part(clip):
    # Locally Uncensored accepts raw base64 with input_video.
    encoded = base64.b64encode(clip).decode()
    return {"type": "input_video", "input_video": {"url": encoded}}


def library_thumbnail(image_id):
    with Image.open(reference_library.reference_path(image_id)) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((THUMBNAIL_SIZE, THUMBNAIL_SIZE))
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=85)
        return buffer.getvalue()


def _collect_images(image_ids):
    """(etiket, bayt) listesi: secili kutuphane gorselleri."""
    images = []
    for image_id in image_ids[:MAX_IMAGES]:
        try:
            images.append((f"Selected library image {image_id}", library_thumbnail(image_id)))
        except OSError:
            continue
    return images


def latest_user_content(text, image_ids, can_see, video=None, audio=None):
    """Son kullanici mesajinin icerigi: metin ve (model gorebiliyorsa) gorseller."""
    if not can_see:
        if image_ids:
            ids = ", ".join(image_ids)
            text += f"\n\n[Attached library image ids: {ids}. The current model cannot see images.]"
        return text

    images = _collect_images(image_ids)
    if not images and video is None and audio is None:
        return text
    parts = [{"type": "text", "text": text}]
    if video is not None:
        parts.append(video_part(video))
    if audio is not None:
        parts.append({"type": "input_audio", "input_audio": {
            "data": base64.b64encode(audio).decode(), "format": "wav"}})
    for label, data in images:
        parts += [{"type": "text", "text": f"{label}:"}, image_part(data)]
    return parts


def _content_tokens(content):
    if isinstance(content, str):
        return estimate_tokens(content)
    return sum(estimate_tokens(p["text"]) if p["type"] == "text" else
               3000 if p["type"] == "input_audio" else IMAGE_TOKENS for p in content)


def build_messages(system, history, latest_content, profile, *, history_limit=HISTORY_TOKENS):
    """history: kayittaki mesajlar (son kullanici mesaji haric). En yeniden geriye sigan kadari alinir."""
    budget = profile.context - profile.max_reply_tokens - estimate_tokens(system) - _content_tokens(latest_content)
    budget = min(budget, history_limit)
    kept = []
    for message in reversed(history):
        text = str(message.get("text") or "").strip()
        if message.get("note"):  # o turda araclarla ne yapildigi (taslak kaydedildi, siraya kondu)
            # Basta ve acikca uygulamanin kaydi olarak: sonda "[Saved draft D2 ...]" diye durunca model bunu
            # taklit edip arac cagirmadan yaziyordu (2026-12-10)
            text = f"(App log, not written by 2D: {message['note'][:MAX_HISTORY_NOTE_CHARS]})\n{text}".strip()
        if message.get("role") == "user" and message.get("images"):
            # Gorseller yalniz gonderildigi turda gosterilir; id'si sonraki turlarda da bilinsin
            # (yoksa "5 sn olsun" gibi devam mesajinda H3 taslagi start_image bulamiyordu, 2026-12-10)
            ids = ", ".join(f"Selected library image {i}" for i in message["images"])
            text = f"{text}\n(Attached with this message: {ids})"
        if message.get("error") or not text:
            continue
        cost = estimate_tokens(text)
        if cost > budget:
            break
        budget -= cost
        kept.append({"role": message["role"], "content": text})
    kept.reverse()

    # Sablonlar sohbetin kullaniciyla baslamasini bekliyor
    while kept and kept[0]["role"] != "user":
        kept.pop(0)
    # Preserve a previous reference ID even when the turn that attached it fell outside the budget.
    recent_ids = next((m["images"] for m in reversed(history) if m.get("images")), [])
    if recent_ids and not any(i in str(m["content"]) for i in recent_ids for m in kept):
        refs = ", ".join(f"Selected library image {i}" for i in recent_ids[:MAX_IMAGES])
        system += f"\nMost recent earlier attachments: {refs}"
    return [{"role": "system", "content": system}, *_alternate([*kept, {"role": "user", "content": latest_content}])]


def _alternate(messages):
    """Hatali cevaplar atlaninca ayni rolden iki mesaj yan yana kalabiliyor; Gemma sablonu buna hata veriyor.
    Ardisik ayni rol tek mesajda birlesir (son mesaj gorselli liste olabilir, o korunur)."""
    merged = []
    for message in messages:
        if merged and merged[-1]["role"] == message["role"]:
            previous = merged.pop()
            message = {"role": message["role"], "content": _join(previous["content"], message["content"])}
        merged.append(message)
    return merged


def _join(first, second):
    if isinstance(first, str) and isinstance(second, str):
        return f"{first}\n\n{second}"
    return [*_as_parts(first), *_as_parts(second)]


def _as_parts(content):
    return [{"type": "text", "text": content}] if isinstance(content, str) else content


def messages_tokens(messages):
    """Mesaj listesinin kaba token tahmini (arac cagrilari ve sonuclari dahil)."""
    total = 0
    for message in messages:
        content = message.get("content") or ""
        total += _content_tokens(content) if content else 4
        for call in message.get("tool_calls") or []:
            total += estimate_tokens(call["function"]["arguments"])
    return total

"""Zincir detayini PNG'nin icinde tutar: IEND'den hemen once iTXt chunk'i, anahtar "zincir", metin UTF-8 JSON.
Dosya yerinde yazilir (yeniden olusturulmaz): kutuphanedeki hardlink'ler kopmaz. IDAT ve ComfyUI'in prompt/workflow
chunk'lari byte byte aynen kalir, yeniden sikistirma yok. Okurken veri okunmaz, chunk basliklari seek ile atlanir.
Sadece standart kutuphane: maintenance/ scriptleri de kullanir."""
from core.compatibility import legacy_parameters
import json
import struct
import zlib

IMZA = b"\x89PNG\r\n\x1a\n"
ANAHTAR = b"zincir"
IEND = struct.pack(">I", 0) + b"IEND" + struct.pack(">I", zlib.crc32(b"IEND"))


def _headers(f):
    """[(tip, chunk_basi, veri_uzunlugu)], IEND dahil."""
    f.seek(0)
    if f.read(8) != IMZA:
        raise ValueError("PNG değil")
    items = []
    while True:
        start = f.tell()
        h = f.read(8)
        if len(h) < 8:
            raise ValueError("PNG yarım: IEND yok")
        n, tip = struct.unpack(">I4s", h)
        items.append((tip, start, n))
        if tip == b"IEND":
            return items
        f.seek(n + 4, 1)


@legacy_parameters(bas="start")
def _is_studio_metadata_chunk(f, type_name, start, n):
    if type_name not in (b"iTXt", b"tEXt") or n < len(ANAHTAR) + 1:
        return False
    f.seek(start + 8)
    return f.read(len(ANAHTAR) + 1) == ANAHTAR + b"\0"


def _read_text(type_name, data):
    govde = data[len(ANAHTAR) + 1:]
    if type_name == b"tEXt":
        return govde.decode("latin-1")
    sikisik, govde = govde[0], govde[2:]  # [1]: sikistirma yontemi (hep zlib)
    govde = govde.split(b"\0", 2)[2]  # dil etiketi ve cevrilmis anahtar
    return (zlib.decompress(govde) if sikisik else govde).decode("utf-8")


@legacy_parameters(yol="path")
def read(path):
    """PNG'deki zincir detayi (dict); yoksa None. Bozuk/yarim dosyada ValueError ya da OSError."""
    with open(path, "rb") as f:
        for tip, start, n in _headers(f):
            if _is_studio_metadata_chunk(f, tip, start, n):
                f.seek(start + 8)
                return json.loads(_read_text(tip, f.read(n)))
    return None


def _chunk(type_name, data):
    return struct.pack(">I", len(data)) + type_name + data + struct.pack(">I", zlib.crc32(type_name + data))


@legacy_parameters(yol="path")
def write(path, metadata):
    """Detayi PNG'ye yazar; eski zincir chunk'i varsa yerini alir. Dosyanin yalniz sonu yeniden yazilir."""
    text = json.dumps(metadata, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    yeni = _chunk(b"iTXt", ANAHTAR + b"\0" + b"\0\0" + b"\0" + b"\0" + text)  # sikistirma yok, dil yok
    with open(path, "r+b") as f:
        bas_liste = _headers(f)
        zincirler = [bas for tip, bas, n in bas_liste if _is_studio_metadata_chunk(f, tip, bas, n)]
        konum = min([*zincirler, bas_liste[-1][1]])  # ilk zincir chunk'i ya da IEND
        f.seek(konum)
        queue = f.read()
        korunan = []  # konumdan sonra zincir olmayan chunk'lar (normalde hic yok) aynen kalir
        for tip, bas, n in bas_liste:
            if bas >= konum and tip != b"IEND" and bas not in zincirler:
                korunan.append(queue[bas - konum:bas - konum + n + 12])
        f.seek(konum)
        f.write(b"".join(korunan) + yeni + IEND)
        f.truncate()

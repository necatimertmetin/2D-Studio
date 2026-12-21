"""Embedded artwork for local music files."""
from io import BytesIO
from pathlib import Path
import base64
import os
import struct
import subprocess
import tempfile

from PIL import Image, ImageOps


FORMATS = {".mp3", ".flac", ".m4a", ".ogg", ".opus"}


def jpeg_art(data):
    with Image.open(BytesIO(data)) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((2000, 2000))
        out = BytesIO()
        image.save(out, "JPEG", quality=92)
        return out.getvalue()


def read_art(path):
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-protocol_whitelist", "file,pipe", "-i", str(path),
         "-map", "0:v:0", "-frames:v", "1", "-c:v", "mjpeg", "-f", "image2pipe", "pipe:1"],
        capture_output=True,
    )
    return result.stdout if result.returncode == 0 else b""


def picture_tag(artwork):
    with Image.open(BytesIO(artwork)) as image:
        width, height = image.size
    mime = b"image/jpeg"
    block = (struct.pack(">II", 3, len(mime)) + mime + struct.pack(">I", 0)
             + struct.pack(">IIIII", width, height, 24, 0, len(artwork)) + artwork)
    return base64.b64encode(block).decode("ascii")


def write_art(path, artwork):
    if path.suffix.lower() not in FORMATS:
        raise ValueError("Kapak gömme MP3, FLAC, M4A, OGG ve Opus için destekleniyor.")
    with tempfile.TemporaryDirectory(prefix=".cover-", dir=path.parent) as directory:
        folder = Path(directory)
        output = folder / ("audio" + path.suffix)
        args = ["ffmpeg", "-v", "error", "-y", "-protocol_whitelist", "file,pipe", "-i", str(path)]
        vorbis = path.suffix.lower() in {".ogg", ".opus"}
        if artwork and not vorbis:
            image = folder / "cover.jpg"
            image.write_bytes(artwork)
            args += ["-i", str(image), "-map", "0:a", "-map", "1:v"]
        else:
            args += ["-map", "0:a"]
        args += ["-map_metadata", "0", "-c", "copy"]
        if artwork and not vorbis:
            args += ["-disposition:v:0", "attached_pic"]
        if vorbis:
            args += ["-metadata:s:a:0", "METADATA_BLOCK_PICTURE=" + (picture_tag(artwork) if artwork else "")]
        if path.suffix.lower() == ".mp3":
            args += ["-id3v2_version", "3"]
        result = subprocess.run([*args, str(output)], capture_output=True)
        if result.returncode:
            raise ValueError("Ses dosyasının kapağı güncellenemedi: " + result.stderr.decode(errors="replace")[-300:])
        if artwork and not read_art(output):
            raise ValueError("Kapak ses dosyasına yazılamadı.")
        os.replace(output, path)

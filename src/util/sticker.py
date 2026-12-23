import json
import os
import re
import struct
import subprocess
import tempfile
import uuid
from io import BytesIO

from PIL import Image, ImageOps

SIZE = 512
MAX_ANIMATED_BYTES = 900 * 1024
MAX_STATIC_BYTES = 90 * 1024
MAX_SECONDS = 8
ANIM_ATTEMPTS = (
    (15, 55, MAX_SECONDS),
    (15, 40, MAX_SECONDS),
    (12, 35, MAX_SECONDS),
    (12, 25, 6),
    (10, 20, 5),
    (8, 15, 4),
)


def _riff_chunks(webp: bytes):
    chunks = []
    pos = 12
    while pos + 8 <= len(webp):
        chunk_id = webp[pos:pos + 4].decode("ascii", errors="replace")
        size = struct.unpack_from("<I", webp, pos + 4)[0]
        end = pos + 8 + size + (size % 2)
        data = webp[pos + 8:pos + 8 + size]
        chunks.append((chunk_id, data))
        pos = end
    return chunks


def _build_vp8x(chunk_id: str, data: bytes) -> tuple[str, bytes]:
    flags = 0x08
    if chunk_id == "VP8 ":
        width = struct.unpack_from("<H", data, 6)[0] & 0x3FFF
        height = struct.unpack_from("<H", data, 8)[0] & 0x3FFF
    else:
        bits = struct.unpack_from("<I", data, 1)[0]
        width = (bits & 0x3FFF) + 1
        height = ((bits >> 14) & 0x3FFF) + 1
        if (bits >> 28) & 1:
            flags |= 0x10
    out = bytearray(10)
    out[0] = flags
    out[4:7] = (width - 1).to_bytes(3, "little")
    out[7:10] = (height - 1).to_bytes(3, "little")
    return "VP8X", bytes(out)


def inject_exif(webp: bytes, pack: str, author: str) -> bytes:
    payload = json.dumps(
        {
            "sticker-pack-id": uuid.uuid4().hex,
            "sticker-pack-name": str(pack or ""),
            "sticker-pack-publisher": str(author or ""),
            "emojis": [""],
        }
    ).encode("utf-8")
    head = bytearray(
        [
            0x49, 0x49, 0x2A, 0x00, 0x08, 0x00, 0x00, 0x00, 0x01, 0x00, 0x41, 0x57, 0x07, 0x00,
            0x00, 0x00, 0x00, 0x00, 0x16, 0x00, 0x00, 0x00,
        ]
    )
    struct.pack_into("<I", head, 14, len(payload))
    exif = bytes(head) + payload
    if len(webp) <= 12 or webp[:4] != b"RIFF" or webp[8:12] != b"WEBP":
        return webp
    chunks = []
    has_vp8x = False
    for chunk_id, data in _riff_chunks(webp):
        if chunk_id == "EXIF":
            continue
        if chunk_id == "VP8X":
            has_vp8x = True
            buf = bytearray(data)
            buf[0] |= 0x08
            data = bytes(buf)
        chunks.append((chunk_id, data))
    if not has_vp8x:
        image = next((item for item in chunks if item[0] in ("VP8 ", "VP8L")), None)
        if image is None:
            return webp
        chunks.insert(0, _build_vp8x(*image))
    chunks.append(("EXIF", exif))
    body = bytearray(b"WEBP")
    for chunk_id, data in chunks:
        body.extend(chunk_id.encode("ascii"))
        body.extend(struct.pack("<I", len(data)))
        body.extend(data)
        if len(data) % 2:
            body.append(0)
    return b"RIFF" + struct.pack("<I", len(body)) + bytes(body)


def parse_sticker_mode(text: str) -> str:
    value = str(text or "")
    if re.search(r"(^|\s)-?crop\b", value, re.I):
        return "crop"
    if re.search(r"(^|\s)-?(fit|contain|pas)\b", value, re.I):
        return "fit"
    return "orig"


def _static_webp(buffer: bytes, mode: str) -> bytes:
    image = Image.open(BytesIO(buffer)).convert("RGBA")
    if mode == "fit":
        image.thumbnail((SIZE, SIZE), Image.LANCZOS)
        canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        canvas.paste(image, ((SIZE - image.width) // 2, (SIZE - image.height) // 2))
        image = canvas
    elif mode == "crop":
        image = ImageOps.fit(image, (SIZE, SIZE), Image.LANCZOS)
    else:
        image.thumbnail((SIZE, SIZE), Image.LANCZOS)
    out = b""
    for quality in (80, 65, 50, 35):
        buf = BytesIO()
        image.save(buf, format="WEBP", quality=quality)
        out = buf.getvalue()
        if len(out) <= MAX_STATIC_BYTES:
            break
    return out


def _video_filter(mode: str, fps: int) -> str:
    if mode == "fit":
        scale = (
            f"scale={SIZE}:{SIZE}:force_original_aspect_ratio=decrease:flags=lanczos,format=rgba,"
            f"pad={SIZE}:{SIZE}:(ow-iw)/2:(oh-ih)/2:color=0x00000000"
        )
    elif mode == "crop":
        scale = f"scale={SIZE}:{SIZE}:force_original_aspect_ratio=increase:flags=lanczos,crop={SIZE}:{SIZE},format=rgba"
    else:
        scale = (
            f"scale='min({SIZE},iw)':'min({SIZE},ih)':force_original_aspect_ratio=decrease:flags=lanczos,"
            "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=rgba"
        )
    return f"fps={fps},{scale},setsar=1"


def _animated_webp(buffer: bytes, mode: str) -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        in_file = os.path.join(tmp, "in.bin")
        with open(in_file, "wb") as handle:
            handle.write(buffer)
        best = None
        for fps, quality, secs in ANIM_ATTEMPTS:
            out_file = os.path.join(tmp, "out.webp")
            cmd = [
                "ffmpeg", "-y", "-v", "error", "-i", in_file, "-t", str(secs), "-an",
                "-vf", _video_filter(mode, fps), "-c:v", "libwebp_anim", "-lossless", "0",
                "-q:v", str(quality), "-compression_level", "6", "-loop", "0", "-vsync", "0", out_file,
            ]
            try:
                subprocess.run(cmd, check=True, capture_output=True, timeout=120)
                with open(out_file, "rb") as handle:
                    data = handle.read()
            except FileNotFoundError as exc:
                raise RuntimeError("ffmpeg tidak ditemukan. Install ffmpeg dulu.") from exc
            except subprocess.CalledProcessError as exc:
                message = exc.stderr.decode(errors="replace").strip().splitlines()[-4:]
                raise RuntimeError(" ".join(message) or "ffmpeg gagal") from exc
            if best is None or len(data) < len(best):
                best = data
            if len(data) <= MAX_ANIMATED_BYTES:
                return data
        raise RuntimeError(
            f"video terlalu berat untuk jadi stiker (hasil {round(len(best or b'') / 1024)}KB). Coba video yang lebih pendek."
        )


async def make_sticker(buffer: bytes, sticker_type: str = "image", mimetype: str = "", pack: str = "", author: str = "", mode: str = "orig") -> bytes:
    is_webp = len(buffer) > 12 and buffer[:4] == b"RIFF" and buffer[8:12] == b"WEBP"
    if is_webp and b"ANIM" in buffer:
        return inject_exif(buffer, pack, author)
    animated = sticker_type == "video" or bool(re.search(r"gif|webm|mp4", mimetype or "", re.I))
    webp = _animated_webp(buffer, mode) if animated else _static_webp(buffer, mode)
    return inject_exif(webp, pack, author)

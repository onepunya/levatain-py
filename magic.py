import mimetypes
from pathlib import Path

DEFAULT_MIME = "application/octet-stream"

SIGNATURES = (
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
    (b"BM", "image/bmp"),
    (b"%PDF-", "application/pdf"),
    (b"PK\x03\x04", "application/zip"),
    (b"PK\x05\x06", "application/zip"),
    (b"OggS", "audio/ogg"),
    (b"ID3", "audio/mpeg"),
    (b"\xff\xfb", "audio/mpeg"),
    (b"\xff\xf3", "audio/mpeg"),
    (b"\xff\xf2", "audio/mpeg"),
    (b"fLaC", "audio/flac"),
    (b"\x1a\x45\xdf\xa3", "video/webm"),
    (b"Rar!\x1a\x07", "application/vnd.rar"),
    (b"7z\xbc\xaf\x27\x1c", "application/x-7z-compressed"),
    (b"\x1f\x8b", "application/gzip"),
    (b"\x00\x00\x01\x00", "image/x-icon"),
)

DESCRIPTIONS = {
    "image/jpeg": "JPEG image data",
    "image/png": "PNG image data",
    "image/gif": "GIF image data",
    "image/webp": "RIFF (little-endian) data, Web/P image",
    "image/bmp": "PC bitmap",
    "application/pdf": "PDF document",
    "application/zip": "Zip archive data",
    "audio/ogg": "Ogg data",
    "audio/mpeg": "Audio file with ID3",
    "audio/wav": "RIFF (little-endian) data, WAVE audio",
    "audio/flac": "FLAC audio bitstream data",
    "audio/mp4": "ISO Media, MPEG v4 system, audio",
    "video/mp4": "ISO Media, MPEG v4 system",
    "video/webm": "WebM",
    "video/x-msvideo": "RIFF (little-endian) data, AVI",
    "application/vnd.rar": "RAR archive data",
    "application/x-7z-compressed": "7-zip archive data",
    "application/gzip": "gzip compressed data",
    "image/x-icon": "MS Windows icon resource",
    DEFAULT_MIME: "data",
}


def _sniff(data):
    head = bytes(data[:4096])
    for prefix, mime in SIGNATURES:
        if head.startswith(prefix):
            return mime
    if head[:4] == b"RIFF" and len(head) >= 12:
        kind = head[8:12]
        if kind == b"WEBP":
            return "image/webp"
        if kind == b"WAVE":
            return "audio/wav"
        if kind == b"AVI ":
            return "video/x-msvideo"
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"M4A ", b"M4B ", b"M4P "):
            return "audio/mp4"
        if brand == b"qt  ":
            return "video/quicktime"
        return "video/mp4"
    return DEFAULT_MIME


def _result(mime, mime_flag):
    return mime if mime_flag else DESCRIPTIONS.get(mime, mime)


def from_buffer(buf, mime=False):
    if isinstance(buf, str):
        buf = buf.encode("utf-8", errors="ignore")
    return _result(_sniff(buf), mime)


def from_file(filename, mime=False):
    path = Path(filename)
    data = b""
    try:
        with path.open("rb") as handle:
            data = handle.read(4096)
    except OSError:
        data = b""
    found = _sniff(data)
    if found == DEFAULT_MIME:
        guessed, _ = mimetypes.guess_type(str(path))
        if guessed:
            found = guessed
    return _result(found, mime)


class Magic:
    def __init__(self, mime=False, magic_file=None, mime_encoding=False, keep_going=False):
        self._mime = mime

    def from_buffer(self, buf):
        return from_buffer(buf, mime=self._mime)

    def from_file(self, filename):
        return from_file(filename, mime=self._mime)

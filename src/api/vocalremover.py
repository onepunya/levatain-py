"""Vocal remover via myedit.online — port of levatain-md src/api/vocalremover.js."""

from __future__ import annotations

import asyncio
import base64
import json
import time
from pathlib import Path

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding as asym_padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

BASE = "https://myedit.online"
UA = (
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/137.0.0.0 Mobile Safari/537.36"
)
PUBLIC_KEY_B64 = (
    "MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAtvujIyahk6iftVcwDe/N2IN6f6YDebIE/"
    "y9HlOe78HjywtLB4f39MkBJyQItum8IaoPn+cS2JHTDG9oGgSuE47kLqVQH51rZ7Aw+L19Sv8B+8p7C"
    "sDDtOM2QjR7ypa/cAugt0ao0t9eH+vMkiMhsYkZ6uvUDgod+KskwjyDTaGXlAlSc8Orztn44xsGSCxU"
    "z86lgsuzRE0VHPYdVHYYMV8xT3qhExvtNobu2z2wxRUM4TLN397CkANGQLScnQlbG92MMVsFoSBrycS"
    "Cjv6zUlBFMmnVR4l5m5CHGbe/2/iNXjhf1aA7XpJVZ/2HybuDUUDSjnsTNDqXU/p2++GT8WQIDAQAB"
)
MIME = {
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "m4a": "audio/mp4",
    "aac": "audio/aac",
    "flac": "audio/flac",
    "ogg": "audio/ogg",
    "opus": "audio/ogg",
}


class MyEditError(RuntimeError):
    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.status = status
        self.name = "MyEditError"


def _headers() -> dict:
    return {
        "user-agent": UA,
        "accept": "application/json, text/plain, */*",
        "origin": BASE,
        "referer": f"{BASE}/en/audio-editor/vocal-remover/edit",
    }


def _gcm_nonce(ts: int, sid: int = 0) -> bytes:
    iv = bytearray(12)
    iv[0:8] = int(ts).to_bytes(8, "big")
    iv[8:12] = int(sid).to_bytes(4, "big")
    return bytes(iv)


async def remove_vocals(buffer: bytes, filename: str = "audio.mp3", timeout_ms: int = 300000) -> dict:
    if not buffer:
        raise MyEditError("Audio file is empty", 400)

    ext = Path(filename).suffix.lstrip(".").lower() or "mp3"
    raw_key = AESGCM.generate_key(bit_length=256)
    aesgcm = AESGCM(raw_key)
    public_key = serialization.load_der_public_key(base64.b64decode(PUBLIC_KEY_B64))

    last_ts = 0

    def next_ts() -> int:
        nonlocal last_ts
        last_ts = max(int(time.time() * 1000), last_ts + 1)
        return last_ts

    def encrypt_bytes(data: bytes, ts: int, sid: int = 0) -> bytes:
        return aesgcm.encrypt(_gcm_nonce(ts, sid), data, None)

    def encrypt_text(text: str, ts: int, sid: int = 0) -> bytes:
        return encrypt_bytes(text.encode("utf-8"), ts, sid)

    def decrypt_bytes(data: bytes, ts: int, sid: int = 0) -> bytes:
        return aesgcm.decrypt(_gcm_nonce(ts, sid), data, None)

    timeout = max(30.0, timeout_ms / 1000)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:

        async def call(url: str, step: str, method: str = "GET", **kwargs):
            response = await client.request(method, url, headers=_headers(), **kwargs)
            if response.status_code >= 400:
                raise MyEditError(f"{step} failed (HTTP {response.status_code})", response.status_code)
            return response

        ts = next_ts()
        # Sesi myedit butuh receipt + key terenkripsi (sama seperti MD).
        # Satu kunci dipakai untuk receipt, s_token, dan URL sesi.
        receipt_plain = json.dumps(
            {"product": "MyEdit", "version": "3.9.0", "versiontype": "3.9.0", "platform": "web"},
            separators=(",", ":"),
        ).encode("utf-8")
        receipt = aesgcm.encrypt(_gcm_nonce(ts), receipt_plain, None)
        encrypted_key = public_key.encrypt(
            raw_key,
            asym_padding.OAEP(mgf=asym_padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(), label=None),
        )
        form = {
            "receipt": base64.b64encode(receipt).decode("utf-8"),
            "key": base64.b64encode(encrypted_key).decode("utf-8"),
            "timestamp": str(ts),
            "filename": filename,
            "filesize": str(len(buffer)),
        }
        response = await client.post(
            f"{BASE}/audio/effect",
            headers={k: v for k, v in _headers().items() if k.lower() != "content-type"},
            files={key: (None, value) for key, value in form.items()},
            timeout=60,
        )
        if response.status_code >= 400:
            raise MyEditError(f"Failed to create session (HTTP {response.status_code})", response.status_code)
        session = response.json()
        if not session.get("s_token") or session.get("s_id") is None:
            raise MyEditError("Incomplete session response", 502)

        token = aesgcm.decrypt(_gcm_nonce(ts), base64.b64decode(session["s_token"]), None).decode("utf-8")
        sid = int(session["s_id"])
        media_id = session.get("mediaId")

        async def session_url() -> str:
            t = next_ts()
            encrypted = encrypt_text(token, t, sid)
            return f"{BASE}/audio/effect/{encrypted.hex()}-{sid}-{t}"

        storage_res = await call(f"{await session_url()}/storage/{media_id}", "Get upload URL")
        storage = (storage_res.json() or {}).get("storage")
        if not storage:
            raise MyEditError("Empty upload URL", 502)

        put = await client.put(
            storage,
            content=buffer,
            headers={
                "content-type": MIME.get(ext, "application/octet-stream"),
                "user-agent": UA,
            },
        )
        if put.status_code >= 400:
            raise MyEditError(f"Audio upload failed (HTTP {put.status_code})", put.status_code)

        apply = {"effect": "VocalRemoval", "source": str(media_id)}
        task_res = await client.patch(
            await session_url(),
            headers=_headers(),
            data=apply,
        )
        if task_res.status_code >= 400:
            raise MyEditError(f"Failed to start processing (HTTP {task_res.status_code})", task_res.status_code)
        task = task_res.json()
        if task.get("task_id") is None:
            raise MyEditError("Missing task_id", 502)

        deadline = time.time() + timeout_ms / 1000
        delay = min((task.get("polling") or {}).get("delay", 4) * 1000, 10000) / 1000
        await asyncio.sleep(delay)
        while time.time() < deadline:
            status_res = await call(f"{await session_url()}/{task['task_id']}", "Check status")
            status = status_res.json() or {}
            state = status.get("status")
            if state == "Done":
                files_out = status.get("files") or []
                vocal = next((f for f in files_out if "vocal" in str(f.get("name", "")).lower()), None)
                if not vocal:
                    vocal = next((f for f in files_out if f.get("mediaId") == 2), None)
                music = next(
                    (f for f in files_out if any(x in str(f.get("name", "")).lower() for x in ("music", "instrument"))),
                    None,
                )
                if not music:
                    music = next((f for f in files_out if f.get("mediaId") == 3), None)
                if not (vocal and vocal.get("url")) and not (music and music.get("url")):
                    raise MyEditError("Finished without a result file", 502)
                return {"vocal": vocal, "music": music}
            if state in ("Error", "Failed", "Cancelled", "Aborted", "Timeout", "Unsupported"):
                raise MyEditError(f"Processing failed: {state}", 422)
            await asyncio.sleep(3)
        raise MyEditError("Timeout menunggu hasil", 408)

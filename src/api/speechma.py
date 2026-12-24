"""Speechma TTS client ported from the MD implementation.

CAPTCHA flow: local Tesseract OCR first, then 2Captcha when configured.
"""
from __future__ import annotations

import asyncio
import base64
import io
import re
import time
from typing import Any

import httpx
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from src.config import config_ref
from src.util.logger import logger

BASE = "https://speechma.com"
CAPTCHA_LEN = 5
DEFAULT_VOICE = "ai-id-id-meditation-f"
UA = (
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/137.0.0.0 Mobile Safari/537.36"
)
HEADERS = {
    "accept": "*/*",
    "accept-language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
    "content-type": "application/json",
    "origin": BASE,
    "referer": f"{BASE}/voice/rina-indonesian",
    "user-agent": UA,
    "sec-ch-ua": '"Chromium";v="137", "Not/A)Brand";v="24"',
    "sec-ch-ua-mobile": "?1",
    "sec-ch-ua-platform": '"Android"',
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin",
}
_rate = {"blocked_until": 0.0, "consecutive_fails": 0}
_ocr_lock = asyncio.Lock()


class SpeechmaError(RuntimeError):
    def __init__(self, message: str, captcha: bool = False):
        super().__init__(message)
        self.captcha = captcha


def _captcha_key() -> str:
    return (config_ref().two_captcha_key or "").strip()


def is_blocked() -> bool:
    return time.time() < _rate["blocked_until"]


def blocked_seconds() -> int:
    return max(0, int(_rate["blocked_until"] - time.time() + 0.999))


def _is_rate_limited(message: str = "") -> bool:
    value = str(message).lower()
    return any(token in value for token in (
        "rate limit", "too many", "429", "busy", "quota", "limit exceeded", "try again later"
    ))


def _image_variants(raw: bytes) -> list[tuple[str, bytes]]:
    image = Image.open(io.BytesIO(raw)).convert("RGB")
    image = ImageOps.grayscale(image)
    height = 120
    width = max(1, round(image.width * height / max(1, image.height)))
    image = image.resize((width, height), Image.Resampling.LANCZOS)
    canvas = Image.new("L", (width + 48, height + 32), 255)
    canvas.paste(image, (24, 16))
    base = ImageOps.autocontrast(canvas)
    variants: list[tuple[str, Image.Image]] = []
    for threshold in (140, 110, 170):
        filtered = base.filter(ImageFilter.MedianFilter(3))
        variants.append((f"threshold-{threshold}", filtered.point(lambda p, t=threshold: 255 if p > t else 0)))
    variants.append(("sharpen", base.filter(ImageFilter.MedianFilter(3)).filter(ImageFilter.UnsharpMask())))
    negated = ImageOps.invert(base).filter(ImageFilter.MedianFilter(3))
    variants.append(("negate-threshold", negated.point(lambda p: 255 if p > 120 else 0)))
    variants.append(("original", Image.open(io.BytesIO(raw)).convert("RGB")))
    output = []
    for name, item in variants:
        buf = io.BytesIO()
        item.save(buf, format="PNG")
        output.append((name, buf.getvalue()))
    return output


async def solve_with_tesseract(base64_image: str) -> str:
    try:
        import pytesseract
        from pytesseract import Output  # noqa: F401
    except ImportError as exc:
        raise SpeechmaError("pytesseract is not installed; moving on to 2Captcha", captcha=True) from exc
    encoded = re.sub(r"^data:image/\w+;base64,", "", base64_image)
    try:
        raw = base64.b64decode(encoded)
        variants = _image_variants(raw)
    except Exception as exc:
        raise SpeechmaError(f"Invalid CAPTCHA image: {exc}", captcha=True) from exc
    votes: dict[str, int] = {}
    seen: list[str] = []
    async with _ocr_lock:
        for name, data in variants:
            try:
                image = Image.open(io.BytesIO(data))
                text = await asyncio.to_thread(
                    pytesseract.image_to_string,
                    image,
                    config="--psm 7 -c tessedit_char_whitelist=0123456789 -c user_defined_dpi=300",
                )
            except Exception as exc:
                if name == "original":
                    logger.warn(f"[speechma] Tesseract OCR failed: {exc}")
                continue
            digits = re.sub(r"\D", "", text or "")
            seen.append(f"{name}={digits or '-'}")
            if len(digits) == CAPTCHA_LEN:
                votes[digits] = votes.get(digits, 0) + 1
                if votes[digits] >= 2:
                    return digits
    if votes:
        return max(votes.items(), key=lambda item: item[1])[0]
    raise SpeechmaError(f"OCR did not produce {CAPTCHA_LEN} digits ({', '.join(seen)})", captcha=True)


async def solve_with_2captcha(base64_image: str) -> str:
    key = _captcha_key()
    if not key:
        raise SpeechmaError("TWOCAPTCHA_KEY is not set", captcha=True)
    body = re.sub(r"^data:image/\w+;base64,", "", base64_image)
    async with httpx.AsyncClient(timeout=300, follow_redirects=True) as client:
        submitted = await client.post(
            "https://2captcha.com/in.php",
            data={"key": key, "method": "base64", "body": body, "json": 1,
                  "numeric": 1, "min_len": CAPTCHA_LEN, "max_len": CAPTCHA_LEN},
        )
        submitted.raise_for_status()
        data = submitted.json()
        if data.get("status") != 1:
            raise SpeechmaError(f"2Captcha submit failed: {data}", captcha=True)
        captcha_id = data.get("request")
        for _ in range(30):
            await asyncio.sleep(3)
            response = await client.get(
                "https://2captcha.com/res.php",
                params={"key": key, "action": "get", "id": captcha_id, "json": 1},
            )
            response.raise_for_status()
            result = response.json()
            if result.get("status") == 1:
                return str(result.get("request", ""))
            if result.get("request") != "CAPCHA_NOT_READY":
                raise SpeechmaError(f"2Captcha: {result}", captcha=True)
    raise SpeechmaError("2Captcha timeout", captcha=True)


async def solve_captcha(image: str) -> str:
    try:
        code = await solve_with_tesseract(image)
        logger.info(f"[speechma] local OCR succeeded: {code}")
        return code
    except Exception as exc:
        logger.warn(f"[speechma] local OCR failed ({exc}), trying 2Captcha...")
    if _captcha_key():
        code = re.sub(r"\D", "", await solve_with_2captcha(image))
        if len(code) != CAPTCHA_LEN:
            raise SpeechmaError(f"2Captcha mengembalikan kode bukan {CAPTCHA_LEN} digit", captcha=True)
        logger.info("[speechma] 2Captcha succeeded")
        return code
    raise SpeechmaError("Failed to solve CAPTCHA. Install Tesseract + pytesseract or set TWOCAPTCHA_KEY", captcha=True)


async def fetch_captcha(client: httpx.AsyncClient) -> dict[str, Any]:
    response = await client.get(f"{BASE}/com.api/captcha/captcha.php", params={"t": int(time.time() * 1000)}, headers=HEADERS)
    response.raise_for_status()
    data = response.json()
    if not data.get("success") or not data.get("img") or not data.get("token"):
        raise SpeechmaError("Invalid captcha response", captcha=True)
    return data


async def validate_captcha(client: httpx.AsyncClient, code: str, token: str) -> str:
    response = await client.post(f"{BASE}/com.api/captcha/captcha.php", headers=HEADERS, json={"code": code, "token": token})
    response.raise_for_status()
    data = response.json()
    passed = (data.get("captcha_pass") or data.get("pass") or data.get("token")
              or (data.get("data") or {}).get("captcha_pass")
              or (data.get("result") or {}).get("captcha_pass"))
    if not passed:
        raise SpeechmaError(data.get("message") or data.get("error") or "Could not get captcha_pass", captcha=True)
    return str(passed)


async def create_tts_job(client: httpx.AsyncClient, text: str, voice: str, captcha_pass: str) -> dict:
    response = await client.post(
        f"{BASE}/com.api/studio-tts.php", headers=HEADERS,
        json={"text": text, "voice": voice, "captcha_pass": captcha_pass},
    )
    content_type = response.headers.get("content-type", "")
    if "audio/" in content_type:
        return {"audio": response.content}
    try:
        data = response.json()
    except ValueError:
        data = {}
    if response.is_error or data.get("error") or data.get("success") is False:
        raise SpeechmaError(data.get("message") or data.get("error") or f"HTTP {response.status_code}")
    if not data.get("job_token"):
        raise SpeechmaError("No job_token")
    return {"job_token": data["job_token"]}


async def poll_job(client: httpx.AsyncClient, job_token: str, max_attempts: int = 24) -> bytes:
    for index in range(max_attempts):
        response = await client.post(
            f"{BASE}/com.api/studio-tts.php", headers=HEADERS,
            json={"action": "poll", "job_token": job_token},
        )
        content_type = response.headers.get("content-type", "")
        if "audio/" in content_type:
            if len(response.content) < 500:
                raise SpeechmaError("Audio terlalu kecil")
            return response.content
        try:
            data = response.json()
        except ValueError:
            data = {}
        message = str(data.get("message") or data.get("error") or data.get("status") or "").lower()
        if data.get("error") or data.get("success") is False:
            raise SpeechmaError(data.get("message") or data.get("error") or "Poll failed")
        if any(token in message for token in ("busy", "queue full", "overloaded")):
            raise SpeechmaError("Speechma sibuk / antrian penuh")
        await asyncio.sleep(1.2 if index < 6 else 2.5)
        if index in (0, 3, 8, 15):
            logger.info(f"[speechma] processing... ({index + 1}/{max_attempts})")
    raise SpeechmaError("Polling timeout (~45s) — Speechma lambat")


async def synthesize(text: str, voice: str | None = None, max_retries: int = 5) -> bytes:
    text = str(text or "").strip()
    if not text:
        raise SpeechmaError("TTS text is empty")
    if is_blocked():
        raise SpeechmaError(f"Speechma rate-limited. Try again in ~{blocked_seconds()}s")
    settings = config_ref()
    voice = (voice or settings.speechma_voice or DEFAULT_VOICE).strip()
    last_error: Exception | None = None
    async with httpx.AsyncClient(timeout=300, follow_redirects=True) as client:
        for attempt in range(1, max(1, int(max_retries)) + 1):
            try:
                logger.info(f"[speechma] attempt {attempt}/{max_retries} | {voice}")
                captcha = await fetch_captcha(client)
                code = await solve_captcha(captcha["img"])
                passed = await validate_captcha(client, code, captcha["token"])
                job = await create_tts_job(client, text, voice, passed)
                audio = job.get("audio") or await poll_job(client, job["job_token"])
                if not audio:
                    raise SpeechmaError("Speechma returned empty audio")
                _rate["consecutive_fails"] = 0
                logger.info(f"[speechma] sukses – {len(audio) / 1024:.1f} KB")
                return audio
            except Exception as exc:
                last_error = exc
                message = str(exc) or type(exc).__name__
                logger.warn(f"[speechma] attempt {attempt} failed: {message}")
                if not getattr(exc, "captcha", False):
                    _rate["consecutive_fails"] += 1
                if _is_rate_limited(message) or _rate["consecutive_fails"] >= 4:
                    backoff = min(300, 30 * (2 ** max(0, _rate["consecutive_fails"] - 1)))
                    _rate["blocked_until"] = time.time() + backoff
                    raise SpeechmaError(f"Speechma rate-limited ({backoff}s): {message}") from exc
                if attempt < max_retries:
                    await asyncio.sleep(0.4 if getattr(exc, "captcha", False) else 1.5 + attempt)
    raise last_error or SpeechmaError("Speechma failed after all retries")

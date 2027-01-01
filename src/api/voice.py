from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import httpx

from src.config import config_ref
from src.util.logger import logger

NAGA_URL = "https://api.naga.ac/v1/audio/speech"
import os
NAGA_MODELS = tuple(x.strip() for x in os.environ.get("NAGA_TTS_MODEL", "eleven-multilingual-v2,tts-1").split(",") if x.strip())
DEFAULT_VOICES = (
    "Shimmer",
    "Alloy",
    "Echo",
    "Fable",
    "Onyx",
    "Nova",
    "Ash",
    "Coral",
    "Sage",
)


class VoiceError(RuntimeError):
    pass


_naga_blocked_until = 0.0


def _naga_key() -> str:
    return (config_ref().naga_api_key or "").strip()


def _dynamic_instructions(text: str) -> str:
    value = (text or "").lower()
    if "?" in value:
        return "Speak with an inquisitive, helpful, and curious tone."
    if "!" in value or "hore" in value:
        return "Speak with high energy and excitement."
    if "maaf" in value or "sayang" in value:
        return "Speak with a soft, empathetic, and gentle tone."
    return "Speak in a natural, clear, and neutral conversational tone."


def _is_model_error(message: str) -> bool:
    import re
    return bool(re.search(r"deprecat|not found|does not exist|unknown model|invalid model|no longer", message or "", re.I))


async def naga_tts(text: str, voice: str | None = None, model: str | None = None) -> bytes:
    key = _naga_key()
    if not key:
        raise VoiceError("NAGA_API_KEY is not set in .env")
    voice = (voice or "Shimmer").strip() or "Shimmer"
    text = (text or "").strip()
    if not text:
        raise VoiceError("Text is empty")
    if len(text) > 2000:
        text = text[:2000]
    last = "Naga TTS failed"
    models = [model] if model else list(NAGA_MODELS)
    async with httpx.AsyncClient(timeout=90) as client:
        for selected_model in models:
            try:
                response = await client.post(
                    NAGA_URL,
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                    json={"model": selected_model, "voice": voice, "input": text,
                          "instructions": _dynamic_instructions(text), "speed": 1.0},
                )
                ctype = response.headers.get("content-type", "")
                if response.status_code == 200 and "audio" in ctype and len(response.content) >= 100:
                    return response.content
                try:
                    payload = response.json()
                    last = (payload.get("error") or {}).get("message") or payload.get("message") or f"Naga TTS HTTP {response.status_code}"
                except Exception:
                    last = f"Naga TTS HTTP {response.status_code}: {response.text[:150]}"
                if not _is_model_error(last):
                    raise VoiceError(last)
                logger.warn(f'[tts] Naga model "{selected_model}" rejected ({last}), trying another model...')
            except VoiceError:
                raise
            except Exception as exc:
                last = f"Naga TTS is unreachable: {exc}"
    raise VoiceError(last)


async def edge_tts_audio(text: str, voice: str | None = None) -> bytes:
    import edge_tts

    chosen = voice or os.environ.get("EDGE_TTS_VOICE") or "id-ID-GadisNeural"
    audio = bytearray()

    async def collect():
        async for chunk in edge_tts.Communicate(text, chosen).stream():
            if chunk["type"] == "audio":
                audio.extend(chunk["data"])

    await asyncio.wait_for(collect(), timeout=30)
    if len(audio) < 100:
        raise VoiceError("Edge TTS returned empty audio.")
    return bytes(audio)


async def generate_voice_note(text: str, voice: str | None = None) -> bytes:
    if not voice or voice.endswith("Neural"):
        try:
            return await edge_tts_audio(text, voice)
        except Exception as exc:
            logger.warn(f"[tts] Edge failed ({type(exc).__name__}: {exc}), trying the others...")
        voice = None
    settings = config_ref()
    chosen = voice or "Shimmer"
    speechma_voice = settings.speechma_voice if chosen in ("Shimmer", "bella", None, "") else chosen
    try:
        from src.api.ocr import has_local_ocr
        from src.api.speechma import SpeechmaError, _captcha_key, synthesize

        if not (has_local_ocr() or _captcha_key()):
            raise RuntimeError("no CAPTCHA solver")

        timeout_ms = max(1000, int(os.environ.get("SPEECHMA_TIMEOUT_MS", "55000")))
        try:
            return await asyncio.wait_for(
                synthesize(text, speechma_voice, max_retries=5), timeout=timeout_ms / 1000
            )
        except (SpeechmaError, asyncio.TimeoutError) as exc:
            logger.warn(f"[tts] Speechma failed ({exc}), trying Naga...")
    except Exception as exc:
        logger.warn(f"[tts] Speechma unavailable ({exc}), trying Naga...")

    low = str(chosen).lower()
    if "rina" in low or "meditation" in low or low.startswith("ai-"):
        chosen = "Nova"
    elif low not in {v.lower() for v in DEFAULT_VOICES}:
        pass
    global _naga_blocked_until
    if time.monotonic() >= _naga_blocked_until:
        try:
            return await naga_tts(text, chosen)
        except VoiceError as exc:
            if "credit" in str(exc).lower():
                _naga_blocked_until = time.monotonic() + 3600
            logger.warn(f"[tts] Naga failed ({exc}), falling back to ElevenLabs...")
    return await elevenlabs(text)


async def elevenlabs(text: str, voice: str = "bella", pitch: float = 0, speed: float = 0.9) -> bytes:
    from urllib.parse import quote
    text = (text or "").strip()
    if not text:
        raise VoiceError("TTS text is empty.")
    url = f"https://api.termai.cc/api/text2speech/elevenlabs?text={quote(text)}&voice={quote(voice)}&pitch={pitch}&speed={speed}&key=Bell409"
    async with httpx.AsyncClient(timeout=90, follow_redirects=True) as client:
        response = await client.get(url)
    if response.status_code >= 400:
        raise VoiceError(f"ElevenLabs error: {response.status_code}")
    if len(response.content) < 100:
        raise VoiceError("ElevenLabs returned empty/invalid audio.")
    ctype = response.headers.get("content-type", "")
    if "json" in ctype or "text/" in ctype:
        raise VoiceError(f"Termai membalas bukan audio: {response.text[:150]}")
    logger.info(f"[tts] Termai OK {len(response.content)}B {ctype}")
    return response.content


def to_voice_note_opus(mp3_or_audio: bytes) -> bytes:
    if not mp3_or_audio:
        return mp3_or_audio
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return mp3_or_audio
    try:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "in.bin"
            dst = Path(tmp) / "out.ogg"
            src.write_bytes(mp3_or_audio)
            subprocess.run(
                [ffmpeg, "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "48000", "-c:a", "libopus", "-b:a", "48k", "-vbr", "on", str(dst)],
                check=True,
                capture_output=True,
                timeout=60,
            )
            data = dst.read_bytes()
            return data or mp3_or_audio
    except Exception as exc:
        logger.warn(f"[voice] opus convert failed: {exc}")
        return mp3_or_audio


async def generate_ptt(text: str, voice: str | None = None) -> tuple[bytes, str]:
    mp3 = await generate_voice_note(text, voice)
    ogg = await asyncio.to_thread(to_voice_note_opus, mp3)
    if ogg[:4] == b"OggS":
        return ogg, "audio/ogg; codecs=opus"
    return mp3, "audio/mpeg"

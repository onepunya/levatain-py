"""Speech for calls: Edge first, Speechma and Naga as fallbacks."""

import asyncio
import os

from src.api.speechma import synthesize
from src.api.voice import edge_tts_audio, naga_tts
from src.config import config_ref
from src.util.logger import logger

PROVIDERS = ("edge", "speechma", "naga")


def order() -> tuple[str, ...]:
    first = (os.environ.get("CALL_TTS") or "edge").strip().lower()
    if first not in PROVIDERS:
        first = "edge"
    return (first, *(name for name in PROVIDERS if name != first))


def _voice(provider: str) -> str:
    if provider == "edge":
        return os.environ.get("CALL_EDGE_VOICE") or "id-ID-GadisNeural"
    if provider == "naga":
        return os.environ.get("CALL_NAGA_VOICE") or "Shimmer"
    return os.environ.get("CALL_SPEECHMA_VOICE") or config_ref().speechma_voice


def signature() -> str:
    """Changes when the provider or voice changes, so cached audio is rebuilt."""
    first = order()[0]
    return f"{first}:{_voice(first)}"


async def synthesize_call(text: str) -> bytes:
    # The device drops the call 90 s after the caller stops talking.
    timeout = float(os.environ.get("CALL_TTS_TIMEOUT") or 25)
    errors = []
    for provider in order():
        engine = {"edge": edge_tts_audio, "speechma": synthesize, "naga": naga_tts}[provider]
        try:
            return await asyncio.wait_for(engine(text, _voice(provider)), timeout=timeout)
        except Exception as exc:
            errors.append(f"{provider}: {type(exc).__name__}: {exc}")
            logger.warn(f"[call] TTS {errors[-1]}")
    raise RuntimeError("call TTS failed (" + "; ".join(errors) + ")")

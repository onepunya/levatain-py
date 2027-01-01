"""AI answer for one turn of a call."""

from pathlib import Path

from src.ai.client import _gemini_chat, chat
from src.calls.audio import to_call_wav

SYSTEM = (
    "You are {persona} on a live phone call. Answer in the caller's language (default Indonesian). "
    "Use at most three short spoken sentences. No markdown, lists, emoji or links."
)
LIMIT = 500


async def answer(settings, folder: Path, text: str = "", audio: bytes | None = None) -> str:
    system = SYSTEM.format(persona=settings.bot_persona)
    prompt = text or "Listen to the attached audio and reply to it."
    messages = [{"role": "user", "content": prompt}]
    if audio is None:
        reply = await chat(messages, system)
    else:
        wav = await to_call_wav(audio, folder)
        files = [{"mime": "audio/wav", "data": wav.read_bytes(), "name": "voice.wav"}]
        wav.unlink(missing_ok=True)
        send = _gemini_chat if settings.gemini_api_key else chat
        reply = await send(messages, system, files)
    return reply.replace("*", "").strip()[:LIMIT]

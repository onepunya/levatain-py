"""Gemini Live: one session per call, so the model remembers the conversation."""

import asyncio
import base64
import io
import json
import os
import re
import time
import wave
from array import array

from src.util.logger import logger

URL = (
    "wss://generativelanguage.googleapis.com/ws/"
    "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
)
CHUNK = 3200  # 100 ms of 16 kHz 16-bit mono


GOODBYE = re.compile(
    r"\b(matiin|matikan|tutup (aja |saja )?(tele?pon|panggilan|call)\w*|tutup (dulu|aja|ya)|(udah|sudah) dulu|"
    r"dadah|bye|sampai (jumpa|nanti)|hang ?up|end (the )?call)\b",
    re.IGNORECASE,
)


def api_key() -> str:
    key = os.environ.get("CALL_GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY")
    return (key or "").strip()


def voice() -> str:
    return os.environ.get("CALL_LIVE_VOICE") or "Kore"


def to_16k(pcm: bytes) -> bytes:
    """Resample 24 kHz 16-bit mono to 16 kHz; length must be a multiple of 6 bytes."""
    source = array("h", pcm)
    out = array("h", bytes(len(pcm) // 3 * 2))
    out[0::2] = source[0::3]
    out[1::2] = array("h", ((a + b) // 2 for a, b in zip(source[1::3], source[2::3])))
    return out.tobytes()


class Session:
    def __init__(self, system: str, auto: bool = False):
        self.auto = auto  # True: Gemini decides when a turn starts and ends
        self.system = system
        self.socket = None

    async def open(self) -> "Session":
        import websockets

        model = os.environ.get("CALL_LIVE_MODEL") or "gemini-live-1"
        setup = {
            "model": f"models/{model}",
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "thinkingConfig": {"thinkingLevel": "MINIMAL"},
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice()}}},
            },
            "systemInstruction": {"parts": [{"text": self.system}]},
            # the call device already detects the end of speech
            "realtimeInputConfig": {"automaticActivityDetection": {"disabled": True}},
            "outputAudioTranscription": {},
        }

        if self.auto:
            del setup["realtimeInputConfig"]
            setup["systemInstruction"]["parts"].append(
                {"text": "Only when the caller clearly says goodbye or asks to hang up, say one short goodbye, then call end_call."}
            )
            setup["inputAudioTranscription"] = {}
            setup["tools"] = [{"functionDeclarations": [{"name": "end_call", "description": "Hang up this phone call."}]}]
            silence = os.environ.get("CALL_LIVE_SILENCE_MS")
            if silence:
                setup["realtimeInputConfig"] = {"automaticActivityDetection": {"silenceDurationMs": int(silence)}}

        async def connect() -> None:
            self.socket = await websockets.connect(f"{URL}?key={api_key()}", max_size=None)
            await self._send({"setup": setup})
            while "setupComplete" not in json.loads(await self.socket.recv()):
                pass

        await asyncio.wait_for(connect(), timeout=15)
        return self

    async def close(self) -> None:
        if self.socket is not None:
            socket, self.socket = self.socket, None
            await socket.close()

    async def _send(self, message: dict) -> None:
        await self.socket.send(json.dumps(message))

    async def turn(self, recording: bytes) -> tuple[bytes, str]:
        """Send the caller's 16 kHz WAV, return (WAV answer, transcript)."""
        with wave.open(io.BytesIO(recording)) as source:
            rate = source.getframerate()
            pcm = source.readframes(source.getnframes())
        await self._send({"realtimeInput": {"activityStart": {}}})
        for start in range(0, len(pcm), CHUNK):
            data = base64.b64encode(pcm[start : start + CHUNK]).decode()
            await self._send({"realtimeInput": {"audio": {"data": data, "mimeType": f"audio/pcm;rate={rate}"}}})
        await self._send({"realtimeInput": {"activityEnd": {}}})
        return await asyncio.wait_for(self._receive(), timeout=30)

    async def duplex(self, mic: asyncio.Queue, play, flush, said, hangup) -> None:
        """Stream both directions at once until the socket fails or the task is cancelled."""

        async def send() -> None:
            while True:
                data = base64.b64encode(await mic.get()).decode()
                await self._send({"realtimeInput": {"audio": {"data": data, "mimeType": "audio/pcm;rate=16000"}}})

        async def receive() -> None:
            pending, words = bytearray(), []
            heard = ""  # ucapan terakhir penelepon
            wants = closed = False  # diminta tutup / sudah menutup
            while True:
                message = json.loads(await self.socket.recv())
                spoken = (message.get("serverContent") or {}).get("inputTranscription") or {}
                heard = (heard + (spoken.get("text") or ""))[-120:]
                wants = wants or bool(GOODBYE.search(heard))
                for call in (message.get("toolCall") or {}).get("functionCalls") or []:
                    if call.get("name") == "end_call":
                        allowed = wants
                        logger.warn(f"[call] end_call {'diterima' if allowed else 'ditolak'}, terdengar: {heard!r}")
                        result = "ok" if allowed else "Rejected: the caller did not ask to hang up. Keep talking."
                        reply = {"id": call.get("id"), "name": "end_call", "response": {"result": result}}
                        await self._send({"toolResponse": {"functionResponses": [reply]}})
                content = message.get("serverContent") or {}
                if closed:
                    continue  # abaikan balasan susulan supaya tidak dobel
                if content.get("interrupted"):
                    pending.clear()
                    await flush()
                for part in (content.get("modelTurn") or {}).get("parts") or []:
                    if "inlineData" in part:
                        pending.extend(base64.b64decode(part["inlineData"]["data"]))
                words.append((content.get("outputTranscription") or {}).get("text") or "")
                # 6 bytes = 3 samples at 24 kHz = 2 samples at 16 kHz
                usable = len(pending) - len(pending) % 6
                if usable:
                    await play(to_16k(bytes(pending[:usable])))
                    del pending[:usable]
                if content.get("turnComplete") or content.get("interrupted"):
                    answer = "".join(words).strip()
                    if answer:
                        await said(answer)
                    # tutup setelah salam penutup selesai, dengan atau tanpa end_call
                    if content.get("turnComplete") and answer and (wants or GOODBYE.search(answer)):
                        logger.warn(f"[call] AI menutup panggilan, terdengar: {heard!r}")
                        closed = True
                        await hangup()
                    words.clear()

        tasks = [asyncio.create_task(send()), asyncio.create_task(receive())]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        finally:
            for task in tasks:
                task.cancel()

    async def say(self, text: str) -> tuple[bytes, str]:
        await self._send({"realtimeInput": {"text": text}})
        return await asyncio.wait_for(self._receive(), timeout=30)

    async def _receive(self) -> tuple[bytes, str]:
        audio, words = bytearray(), []
        start, first = time.monotonic(), None
        while True:
            content = json.loads(await self.socket.recv()).get("serverContent") or {}
            for part in (content.get("modelTurn") or {}).get("parts") or []:
                if "inlineData" in part:
                    first = first or time.monotonic() - start
                    audio.extend(base64.b64decode(part["inlineData"]["data"]))
            words.append((content.get("outputTranscription") or {}).get("text") or "")
            if content.get("turnComplete"):
                break
        if not audio:
            raise RuntimeError("Gemini Live returned no audio")
        logger.warn(f"[call] live suara_pertama={first:.1f}s selesai={time.monotonic() - start:.1f}s")
        out = io.BytesIO()
        with wave.open(out, "wb") as target:
            target.setnchannels(1)
            target.setsampwidth(2)
            target.setframerate(24000)
            target.writeframes(bytes(audio))
        return out.getvalue(), "".join(words).strip()

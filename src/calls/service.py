import asyncio
import base64
import hashlib
import json
import os
import time
import uuid
from pathlib import Path

from src.calls import ai, live
from src.calls.audio import to_call_wav
from src.calls.device.bridge import BridgeError, bridge
from src.calls.device.installer import ensure
from src.calls.tts import signature, synthesize_call
from src.util.logger import logger

INFO = (
    " You are the voice assistant of the WhatsApp bot {name} itself, so answer questions about it. "
    "Its features: AI chat and agent, image editing and generation, song maker, translation, "
    "downloaders (YouTube, TikTok, Instagram, Facebook, X, Pinterest and more), stickers, vocal remover, "
    "BMKG earthquake info, group management, RPG games, daily limits and Basic/Pro/Max plans. "
    "Users type .menu in chat to see all commands. You cannot run commands during a call. "
    "If you do not know a detail, say so instead of guessing."
)


class CallService:
    def __init__(self):
        self.settings = None
        self.notify = None
        self.answer_mode = "off"
        self.calls: dict = {}
        self.tasks: set = set()

    @property
    def folder(self) -> Path:
        path = Path(self.settings.base_dir) / "media/calls"
        path.mkdir(parents=True, exist_ok=True)
        return path

    async def open(self, settings, notify, progress=None) -> None:
        self.settings = settings
        self.notify = notify
        await ensure(Path(settings.base_dir), progress)
        await bridge.start(Path(settings.base_dir), self.on_event)

    @staticmethod
    def _state(settings) -> Path:
        return Path(settings.base_dir) / "session/callbridge.json"

    def set_mode(self, mode: str) -> None:
        self.answer_mode = mode
        path = self._state(self.settings)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"answer": mode}))

    async def restore(self, settings, notify) -> None:
        try:
            mode = json.loads(self._state(settings).read_text())["answer"]
        except (OSError, ValueError, KeyError, TypeError):
            return
        if mode not in ("all", "owner"):
            return
        self.answer_mode = mode
        await self.open(settings, notify)
        await self.wait_ready()
        await self.greeting()

    async def wait_ready(self) -> None:
        for _ in range(100):
            if bridge.ready.is_set():
                return
            if bridge.need_pair:
                raise BridgeError("call device is not paired. Use .call pair <bot number>")
            if not bridge.running:
                break
            await asyncio.sleep(0.2)
        raise BridgeError("call device is not connected. See logs/callbridge.log")

    async def speech(self, text: str) -> Path:
        return await to_call_wav(await synthesize_call(text[:ai.LIMIT]), self.folder, pad=True)

    async def think(self, text: str = "", audio: bytes | None = None) -> str:
        return await ai.answer(self.settings, self.folder, text, audio)

    def live_system(self) -> str:
        name = self.settings.bot_persona
        extra = os.environ.get("CALL_INFO") or ""
        return f"{ai.SYSTEM.format(persona=name)}{INFO.format(name=name)} {extra}".strip()

    def _spawn(self, coro):
        task = asyncio.create_task(coro)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return task

    def _warm(self, call: dict) -> None:
        """Open the Live session while the greeting is still playing."""
        if call["listen"] and live.api_key():
            call["live"] = self._spawn(live.Session(self.live_system(), auto=True).open())

    async def _close_live(self, task) -> None:
        try:
            await (await task).close()
        except Exception as exc:
            logger.warn(f"[call] live close: {type(exc).__name__}: {exc}")

    async def _live_greeting(self, text: str) -> Path | None:
        key = hashlib.sha1(f"{live.voice()}|{text}".encode()).hexdigest()[:12]
        path = self.folder / f"greeting-live-{key}.wav"
        if path.is_file():
            return path
        session = live.Session("Read the text you are given aloud exactly as written, adding nothing.")
        try:
            await session.open()
            sound, _ = await session.say(text)
            (await to_call_wav(sound, self.folder, pad=True)).replace(path)
            return path
        except Exception as exc:
            logger.warn(f"[call] live greeting failed: {type(exc).__name__}: {exc}")
            return None
        finally:
            await session.close()

    async def greeting(self) -> Path:
        text = os.environ.get("CALL_GREETING") or (
            f"Halo, ini {self.settings.bot_persona}. Silakan bicara."
        )
        if live.api_key() and (ready := await self._live_greeting(text)):
            return ready
        path = self.folder / f"greeting-{hashlib.sha1(f"{signature()}|{text}".encode()).hexdigest()[:12]}.wav"
        if not path.is_file():
            (await self.speech(text)).replace(path)
        return path

    def _new(self, chat_id, greeting: Path, listen: bool) -> dict:
        return {
            "chat": chat_id,
            "greeting": greeting,
            "record": self.folder / f"{uuid.uuid4().hex}.wav",
            "listen": listen,
            "answered": False,
            "files": [greeting],
        }

    async def dial(self, chat_id, number: str, speech: Path, listen: bool) -> str:
        if self.calls:
            speech.unlink(missing_ok=True)
            raise BridgeError("another call is still running")
        call_id = uuid.uuid4().hex
        call = self.calls[call_id] = self._new(chat_id, speech, listen)
        self._warm(call)
        await bridge.send(
            cmd="call", id=call_id, to=f"+{number}", greeting=str(speech),
            record=str(call["record"]), listen=listen, live="live" in call,
        )
        return call_id

    def _is_owner(self, event: dict) -> bool:
        lid = str(self.settings.owner_lid or "").split("@")[0]
        number = str(self.settings.owner_number or "")
        return bool(
            (number and event.get("number") == number) or (lid and event.get("from") == lid)
        )

    async def _say(self, chat_id, text: str) -> None:
        if not (self.notify and chat_id):
            return
        try:
            await self.notify(chat_id, text)
        except Exception as exc:
            # A failed chat notice must never end or break the call.
            logger.warn(f"[call] notice not sent: {type(exc).__name__}: {exc}")

    async def on_event(self, event: dict) -> None:
        name = event.get("event")
        call_id = event.get("id")
        call = self.calls.get(call_id)
        if name == "incoming":
            await self._incoming(event)
        elif name == "answered" and call:
            call["answered"] = True
        elif name == "audio" and call:
            self._feed(call_id, call, base64.b64decode(event["data"]))
        elif name == "heard" and call:
            await self._heard(call_id, call, event.get("file"))
        elif name == "ended" and call:
            self._drop(call_id)
            state = "finished" if call["answered"] else "not answered"
            await self._say(call["chat"], f"📞 Call {state} ({event.get('reason')})")
        elif name == "exit":
            chats = [item["chat"] for item in self.calls.values()]
            for key in list(self.calls):
                self._drop(key)
            for chat_id in chats:
                await self._say(chat_id, "📞 Call bridge stopped. See logs/callbridge.log")

    def _feed(self, call_id: str, call: dict, pcm: bytes) -> None:
        # Synchronous on purpose, so the audio frames keep their order.
        if "mic" not in call:
            if not call.get("live"):
                return
            call["mic"] = asyncio.Queue()
            call["duplex"] = self._spawn(self._duplex(call_id, call))
        call["mic"].put_nowait(pcm)

    async def _duplex(self, call_id: str, call: dict) -> None:
        async def play(pcm: bytes) -> None:
            # the bridge reads one command per line, at most 64 KB
            for start in range(0, len(pcm), 16000):
                data = base64.b64encode(pcm[start : start + 16000]).decode()
                await bridge.send(cmd="chunk", id=call_id, data=data)

        async def flush() -> None:
            await bridge.send(cmd="flush", id=call_id)

        async def said(answer: str) -> None:
            self._spawn(self._say(call["chat"], f"📞 AI: {answer}"))

        async def hangup() -> None:
            await bridge.send(cmd="bye", id=call_id)

        try:
            session = await call["live"]
            logger.warn("[call] mode duplex aktif")
            await session.duplex(call["mic"], play, flush, said, hangup)
        except Exception as exc:
            logger.warn(f"[call] duplex failed, using default AI: {type(exc).__name__}: {exc}")
            if call.get("live"):
                self._spawn(self._close_live(call.pop("live")))
            if call_id in self.calls:
                await bridge.send(cmd="fallback", id=call_id)

    def _drop(self, call_id) -> None:
        call = self.calls.pop(call_id, None)
        if not call:
            return
        if call.get("duplex"):
            call["duplex"].cancel()
        if call.get("live"):
            self._spawn(self._close_live(call.pop("live")))
        for path in [*call["files"], call["record"]]:
            if not path.name.startswith("greeting-"):
                path.unlink(missing_ok=True)

    async def _incoming(self, event: dict) -> None:
        call_id = event["id"]
        allowed = self.answer_mode == "all" or (self.answer_mode == "owner" and self._is_owner(event))
        if not allowed or self.calls:
            await bridge.send(cmd="ignore", id=call_id)
            return
        owner = self.settings.owner_number
        chat_id = f"{owner}@s.whatsapp.net" if owner else None
        caller = event.get("number") or event.get("from")
        try:
            greeting = await self.greeting()
        except Exception:
            await bridge.send(cmd="ignore", id=call_id)
            raise
        call = self.calls[call_id] = self._new(chat_id, greeting, True)
        self._warm(call)
        await bridge.send(
            cmd="answer", id=call_id, greeting=str(greeting),
            record=str(call["record"]), listen=True, live="live" in call,
        )
        await self._say(chat_id, f"📲 Answering a call from {caller}")

    async def _heard(self, call_id: str, call: dict, path: str | None) -> None:
        try:
            speech = None
            start, used = time.monotonic(), "live"
            if path and not live.api_key():
                logger.warn("[call] live dilewati: CALL_GEMINI_API_KEY tidak terbaca")
            if path and live.api_key():
                try:
                    if not call.get("live"):
                        call["live"] = self._spawn(live.Session(self.live_system()).open())
                    session = await call["live"]
                    sound, answer = await session.turn(Path(path).read_bytes())
                    speech = await to_call_wav(sound, self.folder, pad=True)
                except Exception as exc:
                    logger.warn(f"[call] live failed, using default AI: {type(exc).__name__}: {exc}")
                    if call.get("live"):
                        self._spawn(self._close_live(call.pop("live")))
            if speech is None:
                used = "lama"
                if path:
                    answer = await self.think(audio=Path(path).read_bytes())
                else:
                    answer = "Maaf, suaramu tidak terdengar. Sampai jumpa."
                speech = await self.speech(answer)
            logger.warn(f"[call] jalur={used} total={time.monotonic() - start:.1f}s")
            call["files"].append(speech)
            await bridge.send(cmd="reply", id=call_id, file=str(speech))
            await self._say(call["chat"], f"📞 AI: {answer}")
        except Exception as exc:
            logger.error(f"[call] reply failed: {type(exc).__name__}: {exc}")
            await bridge.send(cmd="hangup", id=call_id)
            await self._say(call["chat"], f"❌ Call reply failed: {exc}")


service = CallService()

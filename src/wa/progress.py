"""Editable progress messages in chat (port of MD progress.js)."""
from __future__ import annotations

import asyncio
import time

from src.util.logger import logger

BAR_LEN = 12
SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


def render_bar(percent: int) -> str:
    filled = max(0, min(BAR_LEN, round(percent / 100 * BAR_LEN)))
    return "█" * filled + "░" * (BAR_LEN - filled)


class ProgressMessage:
    def __init__(self, sock, chat, quoted=None, min_interval: float = 2.0):
        self.sock = sock
        self.chat = chat
        self.quoted = quoted
        self.min_interval = max(1.5, min_interval)
        self._key = None
        self._last_edit = 0.0
        self._last_text = None
        self._spin = 0
        self._edit_ok = True
        self._lock = asyncio.Lock()

    @staticmethod
    def _render(label: str, percent: int | None) -> str:
        if percent is None:
            return label
        return f"{label}\n[{render_bar(percent)}] {percent}%"

    async def _send(self, text: str) -> None:
        result = await self.sock.send_message(self.chat, {"text": text}, quoted=self.quoted)
        self._key = getattr(result, "ID", None)
        self._last_text = text
        self._last_edit = time.monotonic()
        self._edit_ok = True

    async def _push(self, text: str, force: bool) -> None:
        async with self._lock:
            if text == self._last_text:
                return
            wait = self._last_edit + 1.2 - time.monotonic()
            if not force and time.monotonic() - self._last_edit < self.min_interval:
                return
            if force and wait > 0:
                # Edit yang terlalu rapat sering tidak sempat tampil di WhatsApp.
                await asyncio.sleep(wait)
            try:
                if self._key and self._edit_ok:
                    # send_message mengembalikan None bila edit gagal
                    result = await self.sock.send_message(self.chat, {"text": text, "edit": self._key})
                    if result is not None:
                        self._last_text = text
                        self._last_edit = time.monotonic()
                        return
                    self._edit_ok = False
                await self._send(text)
            except Exception as exc:
                logger.warn(f"[progress] {exc}")

    async def start(self, label: str, percent: int | None = None):
        async with self._lock:
            try:
                await self._send(self._render(label, percent))
            except Exception as exc:
                logger.warn(f"[progress] {exc}")
        return self

    async def update(self, label: str, percent: int | None = None, force: bool = False):
        await self._push(self._render(label, percent), force)

    async def stage(self, label: str, force: bool = False):
        frame = SPINNER[self._spin % len(SPINNER)]
        self._spin += 1
        await self._push(f"{frame} {label}", force)

    async def done(self, text: str):
        await self._push(text, True)

    async def fail(self, text: str):
        await self._push(f"❌ {text}", True)

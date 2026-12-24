import time

from src.config import config_ref
from src.core.identity import mentions_bot
from src.storage.db import save_db
from src.wa.jid import jid_number, jid_to_string
from src.wa.msgCache import cache_message
from src.wa.sock import (
    as_media_message,
    context_info,
    media_has_source,
    media_message,
    message_text,
    mentioned_jids,
    unwrap_message,
)


class Context:
    def __init__(self, **data):
        self.__dict__.update(data)

    @property
    def settings(self):
        return config_ref()

    @property
    def is_private(self) -> bool:
        return not self.is_group

    @property
    def args(self) -> list[str]:
        return (self.raw_args or "").split() if self.raw_args else []

    async def _send(self, to, content, extra=None, quoted=True):
        if isinstance(content, str):
            payload = {"text": content}
        else:
            payload = dict(content or {})
        for key, value in (extra or {}).items():
            if value is not None:
                payload[key] = value
        return await self.sock.send_message(to, payload, quoted=self.raw if quoted else None)

    async def reply(self, content, extra=None, quoted: bool = True):
        return await self._send(self.chat, content, extra, quoted)

    async def send(self, content, extra=None):
        return await self._send(self.chat, content, extra, False)

    async def react(self, emoji: str):
        return await self.sock.send_message(self.chat, {"react": (emoji, self.raw.Info.ID, self.raw.Info.MessageSource.Sender)})

    async def del_msg(self):
        return await self.sock.send_message(
            self.chat,
            {"delete": (self.chat, self.raw.Info.MessageSource.Sender, self.raw.Info.ID)},
        )

    async def typing(self):
        return await self.sock.send_presence_update("composing", self.chat)

    async def save_db(self):
        await save_db()

    def target(self, allow_number: bool = True):
        from src.core.identity import resolve_target

        return resolve_target(self, allow_number=allow_number)

    def has_media(self, *types) -> bool:
        return media_message(self.raw, types or ("image", "video", "audio", "sticker", "document")) is not None

    async def download(self, *types) -> dict | None:
        wanted = types or ("image", "video", "audio", "sticker", "document")
        from src.wa.sock import cached_media_message

        info = context_info(self.raw)
        found = media_message(self.raw, wanted)
        stanza = getattr(info, "stanzaID", "") if info is not None else ""
        if not stanza and isinstance(self.quoted, dict):
            stanza = self.quoted.get("stanzaId") or ""
        # WA kadang mengirim quotedMessage kosong untuk view-once.
        # Isi asli tetap ada di cache pesan, jadi pakai stanzaID.
        if not found and stanza:
            found = cached_media_message(self.chat, stanza, wanted)
        if not found:
            return None

        candidates = [found]
        # View-once yang sudah dibuka bisa ditolak server; coba salinan tanpa flag.
        if getattr(found["media"], "viewOnce", False):
            try:
                plain = type(found["media"])()
                plain.CopyFrom(found["media"])
                plain.viewOnce = False
                candidates.insert(0, {**found, "media": plain})
            except Exception:
                pass
        if found.get("source") == "quoted" or not media_has_source(found["media"]):
            if stanza:
                cached = cached_media_message(self.chat, stanza, wanted)
                if cached:
                    candidates.insert(0, cached)

        last_error = None
        for item in candidates:
            try:
                data = await self.sock.client.download_any(as_media_message(item["type"], item["media"]))
            except Exception as exc:
                last_error = exc
                continue
            if not data:
                last_error = RuntimeError("empty media")
                continue
            mimetype = getattr(item["media"], "mimetype", "") or ""
            return {
                "buffer": data,
                "type": item["type"],
                "media": item["media"],
                "mimetype": mimetype,
            }

        # Terakhir: coba unduh wrapper quoted apa adanya (view-once V1/V2).
        raw_quoted = (self.quoted or {}).get("raw", {}).get("message") if isinstance(self.quoted, dict) else None
        if raw_quoted is not None and raw_quoted.ListFields():
            try:
                data = await self.sock.client.download_any(raw_quoted)
            except Exception as exc:
                last_error = exc
            else:
                if data:
                    return {"buffer": data, "type": found["type"], "media": found["media"], "mimetype": ""}
        if last_error is not None:
            from src.util.logger import logger

            logger.debug(f"[ctx.download] failed: {last_error}")
        return None

    async def get_media(self, *types) -> dict | None:
        return await self.download(*types)


def build_text_context(sock, bot, event) -> dict:
    source = event.Info.MessageSource
    body = message_text(event)
    return {
        "sock": sock,
        "bot": bot,
        "raw": event,
        "body": body,
        "chat": jid_to_string(source.Chat),
        "from": jid_to_string(source.Chat),
        "pushname": event.Info.Pushname or "User",
        "mentioned_jid": mentioned_jids(event),
        "context_info": context_info(event),
        "has_content": bool(
            body
            or media_message(event, ("image", "video", "sticker", "audio", "document"))
        ),
        "_ts": int(time.time() * 1000),
    }


def prepare_quoted(event, bot_nums):
    from src.core.identity import build_quoted

    return build_quoted(event, bot_nums)


def _mention_text(value) -> str:
    return f"@{jid_number(value)}"


__all__ = [
    "Context",
    "build_text_context",
    "prepare_quoted",
    "mentions_bot",
    "cache_message",
    "message_text",
    "unwrap_message",
]

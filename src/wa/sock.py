import asyncio
import base64
import json
import os
from dataclasses import dataclass
from pathlib import Path

from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import Message as ProtoMessage
from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import ExtendedTextMessage
from neonize.utils import ParticipantChange

from src.util.logger import logger
from src.wa.jid import (
    USER_SERVER,
    digits,
    jid_is_group,
    jid_number,
    jid_to_string,
    parse_jid,
    to_jid,
)

MEDIA_KEYS = {
    "image": "imageMessage",
    "video": "videoMessage",
    "audio": "audioMessage",
    "sticker": "stickerMessage",
    "document": "documentMessage",
}


def as_media_message(kind: str, media):
    """neonize download_any() meminta Message utuh."""
    return ProtoMessage(**{MEDIA_KEYS[kind]: media})


def unwrap_message(message, depth: int = 0):
    if message is None or depth > 5:
        return None
    for wrapper in (
        "ephemeralMessage",
        "viewOnceMessage",
        "viewOnceMessageV2",
        "viewOnceMessageV2Extension",
        "documentWithCaptionMessage",
        "editedMessage",
    ):
        part = getattr(message, wrapper, None)
        if part is not None and part.ListFields() and part.message.ListFields():
            return unwrap_message(part.message, depth + 1)
    return message


def message_text(event) -> str:
    inner = unwrap_message(event.Message)
    if inner is None:
        return ""
    if inner.conversation:
        return inner.conversation
    if inner.extendedTextMessage.ListFields():
        return inner.extendedTextMessage.text
    if inner.imageMessage.ListFields():
        return inner.imageMessage.caption
    if inner.videoMessage.ListFields():
        return inner.videoMessage.caption
    if inner.documentMessage.ListFields():
        return inner.documentMessage.caption
    if inner.documentWithCaptionMessage.ListFields():
        doc = inner.documentWithCaptionMessage.message.documentMessage
        return doc.caption
    if inner.buttonsResponseMessage.ListFields():
        return inner.buttonsResponseMessage.selectedButtonID
    if inner.templateButtonReplyMessage.ListFields():
        return inner.templateButtonReplyMessage.selectedID
    if inner.listResponseMessage.ListFields():
        return inner.listResponseMessage.singleSelectReply.selectedRowID
    if inner.interactiveResponseMessage.ListFields():
        reply = inner.interactiveResponseMessage
        try:
            params = json.loads(reply.nativeFlowResponseMessage.paramsJSON or "{}")
            picked = params.get("id") or params.get("selectedId") or params.get("rowId") or params.get("row_id")
        except (ValueError, AttributeError):
            picked = ""
        return str(picked or reply.body.text or "").strip()
    return ""


def context_info(event):
    inner = unwrap_message(event.Message)
    if inner is None:
        return None
    for field, value in inner.ListFields():
        if field.name in ("messageContextInfo", "senderKeyDistributionMessage"):
            continue
        info = getattr(value, "contextInfo", None)
        if info is not None and info.ListFields():
            return info
    return None


def get_quoted_message(event):
    info = context_info(event)
    if info is None:
        return None
    return info.quotedMessage


def media_has_source(media) -> bool:
    """True bila media punya URL/keys untuk diunduh (quoted WA sering kosong)."""
    for name in ("url", "URL", "directPath"):
        if getattr(media, name, "") or "":
            return True
    return bool(getattr(media, "mediaKey", b"") or b"")


def media_message(event, types=("image", "video", "audio", "sticker", "document")):
    inner = unwrap_message(event.Message)
    if inner is None:
        return None
    quoted = unwrap_message(get_quoted_message(event))
    for kind in types:
        key = MEDIA_KEYS.get(kind, f"{kind}Message")
        found = getattr(inner, key, None)
        if found is not None and found.ListFields():
            return {"media": found, "type": kind, "source": "current"}
        if quoted is not None:
            found = getattr(quoted, key, None)
            if found is not None and found.ListFields():
                return {"media": found, "type": kind, "source": "quoted"}
    return None


def cached_media_message(chat: str, message_id: str, types=("image", "video", "audio", "sticker", "document")):
    """Ambil media asli dari cache pesan (quoted view-once kehilangan URL)."""
    if not chat or not message_id:
        return None
    from src.wa.msgCache import get_cached_message

    cached = get_cached_message(chat, message_id)
    if cached is None or not cached.ListFields():
        return None
    wrapper = type("_CachedEvent", (), {"Message": cached})()
    found = media_message(wrapper, types)
    if found is None:
        return None
    return found


def mentioned_jids(event) -> list[str]:
    info = context_info(event)
    if info is None:
        return []
    out: list[str] = []
    for raw in info.mentionedJID:
        value = str(raw)
        if value and value not in out:
            out.append(value)
    participant = str(info.participant or "")
    if participant and participant not in out:
        out.append(participant)
    return out


async def to_buffer(media) -> bytes:
    """Semua media dijadikan bytes dulu: URL, data URI/base64, path file, bytearray."""
    if isinstance(media, str):
        if media.startswith(("http://", "https://")):
            # neonize tidak mengikuti redirect, jadi unduh sendiri
            from src.media.mediaLimit import fetch_buffer_limited

            media = await fetch_buffer_limited(media)
        elif media.startswith("data:"):
            media = base64.b64decode(media.split(",", 1)[1])
        elif os.path.isfile(media):
            media = await asyncio.to_thread(Path(media).read_bytes)
        else:
            raise ValueError("media string bukan URL, data URI, atau file")
    elif isinstance(media, os.PathLike):
        media = await asyncio.to_thread(Path(media).read_bytes)
    elif isinstance(media, (bytearray, memoryview)):
        media = bytes(media)
    elif hasattr(media, "getvalue"):
        media = media.getvalue()
    if not isinstance(media, bytes) or not media:
        raise ValueError("media kosong atau tipenya tidak dikenal")
    return media


class ParticipantError(RuntimeError):
    def __init__(self, code: int):
        super().__init__(f"status {code}")
        self.code = code


@dataclass
class Sock:
    client: object
    settings: object
    group_meta_ttl: float = 300.0

    def __post_init__(self):
        self._group_cache: dict[str, tuple[float, object]] = {}

    @property
    def raw(self):
        return self.client

    def bot_number(self) -> str:
        me = getattr(self.client, "me", None)
        if me is None:
            return ""
        jid = getattr(me, "JID", None)
        return jid_number(jid) if jid is not None else ""

    def bot_numbers(self) -> list[str]:
        numbers: list[str] = []
        me = getattr(self.client, "me", None)
        if me is None:
            return numbers
        for value in (getattr(me, "JID", None), getattr(me, "LID", None)):
            if value is not None:
                number = jid_number(value)
                if number and number not in numbers:
                    numbers.append(number)
        return numbers

    def own_jid(self):
        me = getattr(self.client, "me", None)
        if me is not None:
            jid = getattr(me, "JID", None)
            if jid is not None and jid.User:
                return jid
        return to_jid(self.settings.owner_number)

    async def send_message(self, to, content, quoted=None):
        jid = to if hasattr(to, "User") else to_jid(to)
        if isinstance(content, str):
            content = {"text": content}
        content = dict(content or {})
        mentions = content.get("mentions") or []
        ghost = " ".join(f"@{jid_number(item)}" for item in mentions if jid_number(item)) or None
        # Grup mode LID: tanpa flag ini neonize menandai @nomor@s.whatsapp.net,
        # sehingga yang tampil cuma deretan angka, bukan nama.
        lids = any(
            (jid_to_string(item) if hasattr(item, "User") else str(item)).endswith("@lid")
            for item in mentions
        )
        if content.get("delete"):
            chat, sender, message_id = content["delete"]
            try:
                await self.client.revoke_message(to_jid(chat), to_jid(sender), message_id)
            except Exception as exc:
                logger.debug(f"[sock] delete failed: {exc}")
                raise
            return None
        if content.get("react"):
            emoji, key, *rest = content["react"]
            sender = rest[0] if rest else self.own_jid()
            key_id = getattr(key, "ID", None) or getattr(key, "id", None) or str(key)
            try:
                reaction = await self.client.build_reaction(jid, sender, key_id, emoji)
                return await self.client.send_message(jid, reaction)
            except Exception as exc:
                logger.debug(f"[sock] react failed: {exc}")
                return None
        if content.get("edit"):
            key = content["edit"]
            key_id = getattr(key, "ID", None) or str(key)
            try:
                return await self.client.edit_message(jid, key_id, ProtoMessage(extendedTextMessage=ExtendedTextMessage(text=content.get("text", ""))))
            except Exception as exc:
                logger.warn(f"[sock] edit failed: {exc}")
                return None
        for kind, method_name in (
            ("image", "send_image"),
            ("video", "send_video"),
            ("audio", "send_audio"),
            ("document", "send_document"),
            ("sticker", "send_sticker"),
        ):
            if kind in content and content[kind] is not None:
                method = getattr(self.client, method_name)
                media = await to_buffer(content[kind])
                kwargs = {"quoted": quoted}
                if kind == "sticker":
                    kwargs.update(
                        {
                            "name": content.get("name") or self.settings.bot_name,
                            "packname": content.get("packname") or self.settings.sticker_pack,
                        }
                    )
                elif kind == "audio":
                    kwargs["ptt"] = bool(content.get("ptt"))
                else:
                    kwargs["caption"] = content.get("caption")
                if kind == "audio":
                    return await self._send_audio(jid, media, bool(content.get("ptt")), quoted)
                if kind in ("image", "video") and content.get("viewOnce"):
                    kwargs["viewonce"] = True
                if kind == "video" and content.get("gifPlayback"):
                    kwargs["gifplayback"] = True
                if kind == "document" and content.get("mimetype"):
                    kwargs["mimetype"] = content["mimetype"]
                if kind in ("image", "video", "document"):
                    kwargs["ghost_mentions"] = ghost
                    if lids:
                        kwargs["mentions_are_lids"] = True
                if kind == "document":
                    filename = content.get("filename")
                    if filename:
                        kwargs["filename"] = filename
                return await method(jid, media, **kwargs)
        text = content.get("text", "")
        kwargs = {}
        if ghost:
            kwargs["ghost_mentions"] = ghost
        if lids:
            kwargs["mentions_are_lids"] = True
        if content.get("link_preview"):
            kwargs["link_preview"] = True
        if quoted is not None:
            return await self.client.reply_message(text, quoted, to=jid, **kwargs)
        return await self.client.send_message(jid, text, **kwargs)

    async def _send_audio(self, jid, media, ptt: bool, quoted):
        logger.info(f"[audio] menyiapkan {len(media)}B ptt={ptt} (upload + ffprobe)")
        try:
            message = await asyncio.wait_for(self.client.build_audio_message(media, ptt, quoted), 60)
        except Exception as exc:
            logger.error(f"[audio] build gagal: {type(exc).__name__}: {exc}")
            if quoted is None:
                raise
            logger.info("[audio] coba lagi tanpa quoted")
            message = await asyncio.wait_for(self.client.build_audio_message(media, ptt, None), 60)
        audio = message.audioMessage
        if audio.mimetype in ("audio/ogg", "application/ogg"):
            # neonize menebak "audio/ogg" saja; voice note butuh codec-nya disebut.
            audio.mimetype = "audio/ogg; codecs=opus"
        elif ptt:
            # Bukan Opus (konversi gagal): kirim sebagai audio biasa supaya bisa diputar.
            audio.PTT = False
        logger.info(f"[audio] mengirim {audio.mimetype} {audio.seconds}s")
        try:
            result = await asyncio.wait_for(self.client.send_message(jid, message), 60)
        except Exception as exc:
            logger.error(f"[audio] kirim gagal: {type(exc).__name__}: {exc}")
            raise
        logger.info(f"[audio] terkirim id={getattr(result, 'ID', '?')} {audio.mimetype} {audio.fileLength}B {audio.seconds}s")
        return result

    async def send_presence_update(self, state: str, jid) -> None:
        try:
            from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import ChatPresence, ChatPresenceMedia

            value = {"composing": ChatPresence.COMPOSING, "paused": ChatPresence.PAUSED}.get(state)
            if value is not None:
                await self.client.send_chat_presence(
                    to_jid(jid),
                    value,
                    ChatPresenceMedia.ChatPresenceMediaTEXT,
                )
        except Exception:
            pass

    async def get_group_info(self, jid):
        target = jid_to_string(jid if hasattr(jid, "User") else to_jid(jid))
        now = asyncio.get_running_loop().time()
        cached = self._group_cache.get(target)
        if cached and now - cached[0] < self.group_meta_ttl:
            return cached[1]
        try:
            info = await self.client.get_group_info(to_jid(target))
            self._group_cache[target] = (now, info)
            return info
        except Exception:
            if cached:
                return cached[1]
            raise

    def bust_group_cache(self, jid) -> None:
        self._group_cache.pop(jid_to_string(jid if hasattr(jid, "User") else to_jid(jid)), None)

    def cached_group_info(self, jid):
        cached = self._group_cache.get(jid_to_string(jid if hasattr(jid, "User") else to_jid(jid)))
        return cached[1] if cached else None

    async def update_participants(self, group_jid, target_jid, action: str):
        changes = {
            "remove": ParticipantChange.REMOVE,
            "kick": ParticipantChange.REMOVE,
            "promote": ParticipantChange.PROMOTE,
            "demote": ParticipantChange.DEMOTE,
            "add": ParticipantChange.ADD,
        }
        change = changes.get(action)
        if change is None:
            raise ValueError(f"unknown participant action: {action}")
        group = to_jid(group_jid)
        self.bust_group_cache(group)
        result = await self.client.update_group_participants(group, [to_jid(target_jid)], change)
        self.bust_group_cache(group)
        for item in result or []:
            if getattr(item, "Error", 0):
                raise ParticipantError(item.Error)
        return result

    async def kick(self, group_jid, target_jid):
        return await self.update_participants(group_jid, target_jid, "remove")

    async def promote(self, group_jid, target_jid):
        return await self.update_participants(group_jid, target_jid, "promote")

    async def demote(self, group_jid, target_jid):
        return await self.update_participants(group_jid, target_jid, "demote")

    async def add_member(self, group_jid, target_jid):
        return await self.update_participants(group_jid, target_jid, "add")

    async def invite_code(self, group_jid, revoke: bool = False) -> str:
        link = await self.client.get_group_invite_link(to_jid(group_jid), revoke=revoke)
        return str(link).rsplit("/", 1)[-1]

    async def invite_link(self, group_jid, revoke: bool = False) -> str:
        link = await self.client.get_group_invite_link(to_jid(group_jid), revoke=revoke)
        return str(link)

    async def set_subject(self, group_jid, text: str):
        result = await self.client.set_group_name(to_jid(group_jid), text)
        self.bust_group_cache(group_jid)
        return result

    async def set_description(self, group_jid, text: str):
        topic_id = await self.client.generate_message_id()
        result = await self.client.set_group_topic(to_jid(group_jid), topic_id, topic_id, text)
        self.bust_group_cache(group_jid)
        return result

    async def set_photo(self, group_jid, file_or_bytes):
        result = await self.client.set_group_photo(to_jid(group_jid), file_or_bytes)
        self.bust_group_cache(group_jid)
        return result

    async def leave_group(self, group_jid):
        return await self.client.leave_group(to_jid(group_jid))

    async def create_group(self, name: str, participants: list):
        jids = [to_jid(item) for item in participants]
        return await self.client.create_group(name, jids)

    async def download_media(self, message) -> bytes:
        target = unwrap_message(message) if hasattr(message, "Message") else message
        if hasattr(message, "Message"):
            found = media_message(message)
            if found:
                target = as_media_message(found["type"], found["media"])
        return await self.client.download_any(target)

    async def get_about(self, jid):
        try:
            res = await self.client.get_user_info(to_jid(jid))
            text = res[0].UserInfo.Status if res else ""
            return str(text).strip()[:139] or None
        except Exception:
            return None

    async def get_avatar_url(self, jid):
        try:
            picture = await self.client.get_profile_picture(to_jid(jid))
            return picture.URL or None
        except Exception:
            return None

    async def get_business(self, jid):
        try:
            biz = await self.client.get_business_profile(to_jid(jid))
            if not any(
                (
                    getattr(biz, "description", ""),
                    getattr(biz, "category", ""),
                    getattr(biz, "email", ""),
                    getattr(biz, "website", ""),
                )
            ):
                return None
            return {
                "description": (biz.description or "").strip()[:220] or None,
                "category": biz.category or None,
                "email": biz.email or None,
                "website": biz.website or None,
            }
        except Exception:
            return None

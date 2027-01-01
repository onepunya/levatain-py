from __future__ import annotations

import asyncio
import io
import json
import mimetypes
import os
import os
import re
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace as NS
from zoneinfo import ZoneInfo

from PIL import Image
from stareys import Client, Events
from stareys._engine.client._shared import _native_flow_biz_node
from stareys._engine.messages.wa_message import WAMessage, WAMessageKey
from stareys._engine.proto import WAProto_pb2 as proto

from src.util.logger import logger
from src.wa.fulltrace import FullTrace
from src.wa.hosted import skip_hosted_devices

Message = proto.Message
ContextInfo = proto.ContextInfo
ExtendedTextMessage = proto.Message.ExtendedTextMessage
AudioMessage = proto.Message.AudioMessage
ContactMessage = proto.Message.ContactMessage
FutureProofMessage = proto.Message.FutureProofMessage

USER = "s.whatsapp.net"


@dataclass(frozen=True)
class JID:
    User: str = ""
    Server: str = USER
    Device: int = 0

    def __str__(self) -> str:
        return f"{self.User}@{self.Server}" if self.User else ""

    def __bool__(self) -> bool:
        return bool(self.User)


def build_jid(user: str, server: str = USER) -> JID:
    return JID(user, server)


def parse(value) -> JID:
    if isinstance(value, JID):
        return value
    text = str(value or "")
    user, _, server = text.partition("@")
    return JID(user.split(":")[0], server or USER)


def JIDToNonAD(jid) -> JID:
    return parse(jid)


class ParticipantChange(Enum):
    ADD = "add"
    REMOVE = "remove"
    PROMOTE = "promote"
    DEMOTE = "demote"


@dataclass
class SendResult:
    ID: str


@dataclass
class Participant:
    JID: JID
    LID: JID
    PhoneNumber: JID
    IsAdmin: bool = False
    IsSuperAdmin: bool = False


def sniff(data: bytes, default: str) -> str:
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"\x89PNG":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:4] == b"OggS":
        return "audio/ogg; codecs=opus"
    if data[4:8] == b"ftyp":
        return "audio/mp4" if default.startswith("audio") else "video/mp4"
    return default


async def _run(*args: str) -> bytes:
    process = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    out, err = await asyncio.wait_for(process.communicate(), 120)
    if process.returncode:
        raise RuntimeError(err.decode(errors="ignore")[-200:])
    return out


async def duration(data: bytes) -> int:
    if not shutil.which("ffprobe"):
        return 0
    with tempfile.NamedTemporaryFile() as handle:
        handle.write(data)
        handle.flush()
        try:
            out = await _run("ffprobe", "-v", "error", "-show_entries", "format=duration",
                             "-of", "csv=p=0", handle.name)
            return int(float(out.strip() or 0) + 0.5)
        except Exception:
            return 0


def thumbnail(data: bytes) -> bytes:
    try:
        image = Image.open(io.BytesIO(data)).convert("RGB")
        image.thumbnail((100, 100))
        buf = io.BytesIO()
        image.save(buf, "JPEG", quality=60)
        return buf.getvalue()
    except Exception:
        return b""


CACHE_TTL = 300.0


def install_cache(socket) -> dict:
    store: dict = {}
    fetch_meta, fetch_devices = socket.group_metadata, socket.get_usync_devices

    async def cached(key, fetch):
        hit = store.get(key)
        if hit and time.monotonic() - hit[0] < CACHE_TTL:
            return hit[1]
        value = await fetch()
        if len(store) > 500:
            store.clear()
        store[key] = (time.monotonic(), value)
        return value

    async def group_metadata(jid: str):
        return await cached(("group", jid), lambda: fetch_meta(jid))

    async def get_usync_devices(jids, **kw):
        key = ("devices", tuple(sorted(j for j in jids if j)), tuple(sorted(kw.items())))
        return list(await cached(key, lambda: fetch_devices(jids, **kw)))

    socket.group_metadata, socket.get_usync_devices = group_metadata, get_usync_devices
    return store


RAHASIA = ("creds.", "app_state.", "tctoken.", "message.decrypted", "messaging-history.", "connection.")


def ringkas(data, batas: int = 240) -> str:
    teks = re.sub(r"\d{7,}", lambda m: m[0][:3] + "***" + m[0][-2:], str(data))
    return teks[:batas]


HIDDEN_KEYS = ("secret", "mediakey", "sha256", "thumbnail", "devicelist", "messagecontextinfo",
               "signature", "sidecar", "waveform", "token", "directpath", "url")


def clean(value):
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()
                if v not in (None, "", [], {}) and not any(h in str(k).lower().replace("_", "") for h in HIDDEN_KEYS)}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value[:5]]
    if isinstance(value, str) and len(value) > 120:
        return value[:120] + "..."
    return value


class NewAClient:

    def __init__(self, session_dir: str):
        level = os.environ.get("STAREYS_LOG", "").strip().lower() or "silent"
        self.stareys = Client(session_dir, reconnect=True, log_level=level)
        if os.environ.get("STAREYS_TRACE", "").strip() == "1":
            self.stareys.on_raw()(self._trace)
        self._trace_to = ""
        self._trace_task: asyncio.Task | None = None
        self._trace_buffer: list[str] = []
        self._trace_json = ""
        self.stareys.on_raw()(self._collect)
        self.full = FullTrace()
        self.stareys.on_raw()(self.full.event)
        self.me = None
        self.handlers: dict[str, object] = {}
        self._stopped = asyncio.Event()
        self._tasks: set[asyncio.Task] = set()

        if os.getenv("STAREYS_DEBUG") == "1":
            @self.stareys.on_raw()
            async def pantau(event):
                isi = "(disembunyikan)" if event.name.startswith(RAHASIA) else ringkas(event.data)
                logger.info(f"[debug] {event.name}: {isi}")

        @self.stareys.on(Events.QR_CODE)
        async def qr(event):
            await self._fire("qr", str(event.qr))

        @self.stareys.on(Events.CONNECTED)
        async def connected(event):
            self._load_me()
            await self._fire("connected", NS())

        @self.stareys.on(Events.DISCONNECTED)
        async def disconnected(event):
            reason = str(getattr(event, "last_disconnect", "") or "")
            await self._fire("disconnected", NS(status=reason))
            if "401" in reason or "logged out" in reason.lower():
                await self._fire("logged_out", NS())
                self._stopped.set()

    async def _trace(self, event) -> None:
        secret = ("creds.", "app_state.", "tctoken.", "message.decrypted", "messaging-history.")
        body = "(disembunyikan)" if event.name.startswith(secret) else str(event.data)[:300]
        logger.info(f"[trace] {event.name}: {body}")

    TRACE_SKIP = ("creds.", "app_state.", "tctoken.", "messaging-history.", "message.decrypted",
                  "messages.update", "message-receipt.", "presence.", "chats.", "contacts.",
                  "lid-mapping.")

    async def _collect(self, event) -> None:
        if not self._trace_to or event.name.startswith(self.TRACE_SKIP) or len(self._trace_buffer) >= 30:
            return
        data = event.data
        if event.name == "messages.upsert":
            keys = [m.get("key", {}) for m in data.get("messages", [])] if isinstance(data, dict) else []
            if all(k.get("fromMe", k.get("from_me")) for k in keys):
                return
        action = data.get("action", "") if isinstance(data, dict) else ""
        label = f"{event.name} {action}".strip()
        self._trace_buffer.append(label)
        body = json.dumps(clean(data), indent=1, ensure_ascii=False, default=str).replace("```", "'''")
        self._trace_json = body if len(body) <= 1800 else body[:1800] + "\n... (dipotong)"

    INTRO = (
        "⚡ *STAREYS LIVE LOG*\n▱▱▱▱▱ Booting logger...",
        "⚡ *STAREYS LIVE LOG*\n▰▰▱▱▱ Hooking into engine...",
        "⚡ *STAREYS LIVE LOG*\n▰▰▰▰▱ Monitoring WhatsApp protocol...",
        "⚡ *STAREYS LIVE LOG*\n▰▰▰▰▰ Listening for triggered events",
    )
    EDIT_LIMIT = 14 * 60

    @property
    def tracing(self) -> bool:
        return bool(self._trace_to) or self.full.active

    def start_full_trace(self, chat) -> None:
        self.stop_trace()

        async def send(data: bytes, name: str):
            return await self.send_document(parse(chat), data, filename=name, mimetype="text/plain")

        self.full.start(send)

    def start_trace(self, chat) -> None:
        self.stop_trace()
        self._trace_to = str(parse(chat))
        self._trace_task = asyncio.create_task(self._flush_trace())

    def stop_trace(self) -> None:
        self.full.stop()
        self._trace_to = ""
        self._trace_buffer = []
        if self._trace_task:
            self._trace_task.cancel()
            self._trace_task = None

    async def _new_panel(self):
        chat = parse(self._trace_to)
        sent = await self.send_message(chat, self.INTRO[0])
        for frame in self.INTRO[1:]:
            await asyncio.sleep(1.2)
            await self.edit_message(chat, sent.ID, Message(conversation=frame))
        return sent.ID

    async def _flush_trace(self) -> None:
        chat = parse(self._trace_to)
        panel, born, total, rows = None, 0.0, 0, []
        while self._trace_to and not self._stopped.is_set():
            try:
                if panel is None or time.monotonic() - born > self.EDIT_LIMIT:
                    panel, born = await self._new_panel(), time.monotonic()
                if self._trace_buffer:
                    lines, self._trace_buffer = self._trace_buffer, []
                    total += len(lines)
                    stamp = datetime.now(ZoneInfo("Asia/Jakarta")).strftime("%H:%M:%S")
                    rows = (rows + [f"`{stamp}` ▸ {line}" for line in lines])[-5:]
                    text = ("⚡ *STAREYS LIVE LOG*\n_Monitoring WhatsApp protocol_\n\n"
                            + "\n".join(rows)
                            + f"\n\n```\n{self._trace_json}\n```"
                            + f"\n\n🟢 Live · {total} events triggered")
                    await self.edit_message(chat, panel, Message(conversation=text))
            except Exception as exc:
                logger.warn(f"[trace] gagal kirim: {exc}")
                panel = None
                await asyncio.sleep(30)
            await asyncio.sleep(5)

    @property
    def engine(self):
        return self.stareys.engine

    def on(self, name: str, handler) -> None:
        self.handlers[name] = handler

    async def _fire(self, name: str, event) -> None:
        handler = self.handlers.get(name)
        if handler is None:
            return
        try:
            await handler(self, event)
        except Exception as exc:
            logger.error(f"[{name}] {type(exc).__name__}: {exc}")

    def _spawn(self, coro) -> None:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def connect(self) -> None:
        self._stopped.clear()
        await self.stareys.start()
        self._cache = install_cache(self.engine.socket)
        skip_hosted_devices(self.engine.socket)
        self.engine.socket.events.on("node", self.full.incoming)
        self.engine.socket.events.on("node.outgoing", self.full.outgoing)
        if self._trace_to:
            self.start_trace(self._trace_to)
        self.engine.on("messages.upsert", self._on_upsert)
        self.engine.on("call", self._on_call)
        self.engine.on("group-participants.update", self._on_participants)
        self.engine.on("groups.update", self._on_groups_update)
        self.engine.on("groups.upsert", self._on_groups_upsert)

    async def idle(self) -> None:
        await self._stopped.wait()

    async def stop(self) -> None:
        self._stopped.set()
        if self._trace_task:
            self._trace_task.cancel()
        await self.stareys.stop()

    async def PairPhone(self, phone: str, *_args) -> str:
        return await self.stareys.request_pairing_code(phone)

    def _load_me(self) -> None:
        me = self.engine.socket.auth.creds.me
        if me is None:
            return
        jid = parse(me.id)
        lid = parse(me.lid) if me.lid else None
        self.me = NS(JID=jid, LID=lid)

    def _alt(self, jid: str) -> JID:
        alt = self.engine._alt_jid_preserve_device(jid)
        return parse(alt) if alt else JID("", "")

    async def convert(self, item) -> NS:
        chat = item.key.remote_jid
        is_group = chat.endswith("@g.us")
        if item.key.from_me and self.me:
            sender = str(self.me.JID)
        else:
            sender = item.key.participant or chat
        alt = self._alt(sender)
        if not alt and is_group and sender.endswith("@lid"):
            try:
                await self.get_group_info(parse(chat))
            except Exception as exc:
                logger.debug(f"[lid] {exc}")
            alt = self._alt(sender)
        source = NS(Chat=parse(chat), Sender=parse(sender), SenderAlt=alt,
                    IsFromMe=item.key.from_me, IsGroup=is_group)
        info = NS(MessageSource=source, ID=item.key.id, Pushname=item.push_name or "",
                  Timestamp=item.message_timestamp)
        return NS(Info=info, Message=item.message, raw=item)

    async def _on_upsert(self, upsert) -> None:
        for item in upsert.messages:
            self._spawn(self._deliver(item))

    async def _deliver(self, item) -> None:
        event = await self.convert(item)
        if event.Info.Pushname and not item.key.from_me:
            await self._fire("push_name", NS(NewPushName=event.Info.Pushname,
                                             JID=event.Info.MessageSource.Sender))
        await self._fire("message", event)

    async def _on_call(self, calls) -> None:
        for call in calls:
            if call.get("status") != "offer" or call.get("offline"):
                continue
            chat = parse(call.get("chat_id"))
            meta = NS(callCreator=parse(call.get("from_jid")), callID=call.get("id"))
            setattr(meta, "from", chat)
            self._spawn(self._fire("call", NS(basicCallMeta=meta)))

    async def _on_participants(self, data) -> None:
        self._cache.clear()
        people = [parse(p if isinstance(p, str) else p.get("id")) for p in data.get("participants", [])]
        action = data.get("action")
        event = NS(JID=parse(data["id"]), Name=NS(Name=""),
                   Join=people if action == "add" else [],
                   Leave=people if action == "remove" else [],
                   Promote=people if action == "promote" else [],
                   Demote=people if action == "demote" else [])
        self._spawn(self._fire("group_info", event))

    async def _on_groups_update(self, updates) -> None:
        self._cache.clear()
        for item in updates:
            event = NS(JID=parse(item["id"]), Name=NS(Name=item.get("subject") or ""),
                       Join=[], Leave=[], Promote=[], Demote=[])
            self._spawn(self._fire("group_info", event))

    async def _on_groups_upsert(self, groups) -> None:
        for item in groups:
            jid = item["id"] if isinstance(item, dict) else item.id
            subject = item.get("subject", "") if isinstance(item, dict) else item.subject
            info = NS(JID=parse(jid), GroupName=NS(Name=subject or ""))
            self._spawn(self._fire("joined_group", NS(GroupInfo=info)))

    async def generate_message_id(self) -> str:
        import secrets

        return "3EB0" + secrets.token_hex(9).upper()

    async def send_message(self, to, message, ghost_mentions: str | None = None,
                           mentions_are_lids: bool = False, link_preview: bool = False, **_):
        jid = str(parse(to))
        if isinstance(message, str):
            text, message = message, Message()
            if ghost_mentions:
                message.extendedTextMessage.text = text
            else:
                message.conversation = text
        if ghost_mentions:
            self._mention(message, ghost_mentions, mentions_are_lids)
        body = message.associatedChildMessage.message if message.HasField("associatedChildMessage") else message
        media = next((name[: -len("Message")] for name in
                      ("imageMessage", "videoMessage", "audioMessage", "stickerMessage",
                       "documentMessage", "ptvMessage") if body.HasField(name)), None)
        nodes = None
        if message.HasField("interactiveMessage") and message.interactiveMessage.HasField("nativeFlowMessage"):
            nodes = [_native_flow_biz_node()]
        mulai = time.monotonic()
        message_id = await self.engine._send_proto_message(
            jid, message,
            stanza_type="media" if media else "text",
            enc_extra_attrs={"mediatype": media} if media else None,
            fanout=True, include_phash=False, wait_ack=False, timeout_s=30.0,
            additional_nodes=nodes,
        )
        lama = time.monotonic() - mulai
        if lama > 1.5:
            logger.warn(f"[kirim] lambat {lama:.1f}s ke {jid.partition('@')[2]}")
        return SendResult(message_id)

    @staticmethod
    def _mention(message, ghost: str, lids: bool) -> None:
        server = "lid" if lids else USER
        tokens = [token.lstrip("@") for token in ghost.split()]
        jids = [token if "@" in token else f"{token}@{server}" for token in tokens]
        for name in ("extendedTextMessage", "imageMessage", "videoMessage", "documentMessage"):
            if message.HasField(name):
                getattr(message, name).contextInfo.mentionedJid.extend(jids)
                return

    @staticmethod
    def _quote(message, quoted) -> None:
        if quoted is None:
            return
        for name in ("extendedTextMessage", "imageMessage", "videoMessage", "audioMessage",
                     "stickerMessage", "documentMessage"):
            if message.HasField(name):
                context = getattr(message, name).contextInfo
                context.stanzaId = quoted.Info.ID
                context.participant = str(quoted.Info.MessageSource.Sender)
                context.quotedMessage.CopyFrom(quoted.Message)
                return

    async def reply_message(self, text: str, quoted, to=None, ghost_mentions=None,
                            mentions_are_lids=False, **_):
        message = Message()
        message.extendedTextMessage.text = text
        self._quote(message, quoted)
        target = to or quoted.Info.MessageSource.Chat
        return await self.send_message(target, message, ghost_mentions=ghost_mentions,
                                       mentions_are_lids=mentions_are_lids)

    async def _upload(self, target, data: bytes, media_type: str) -> None:
        encrypted, upload = await self.engine._prepare_media_upload(
            "upload@s.whatsapp.net", data, media_type=media_type, timeout_s=60.0)
        self.engine._set_media_upload_fields(target, encrypted, upload)

    async def build_image_message(self, data: bytes, caption=None, quoted=None,
                                  viewonce=False, **_):
        message = Message()
        image = message.imageMessage
        await self._upload(image, data, "image")
        image.mimetype = sniff(data, "image/jpeg")
        image.caption = caption or ""
        image.viewOnce = viewonce
        image.jpegThumbnail = thumbnail(data)
        try:
            image.width, image.height = Image.open(io.BytesIO(data)).size
        except Exception:
            pass
        self._quote(message, quoted)
        return message

    async def build_video_message(self, data: bytes, caption=None, quoted=None,
                                  viewonce=False, gifplayback=False, **_):
        if data[4:8] != b"ftyp":
            with tempfile.TemporaryDirectory() as folder:
                source, target = Path(folder, "in"), Path(folder, "out.mp4")
                source.write_bytes(data)
                await _run("ffmpeg", "-y", "-i", str(source), "-pix_fmt", "yuv420p",
                           "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-movflags",
                           "+faststart", str(target))
                data = target.read_bytes()
        message = Message()
        video = message.videoMessage
        await self._upload(video, data, "video")
        video.mimetype = "video/mp4"
        video.caption = caption or ""
        video.viewOnce = viewonce
        video.gifPlayback = gifplayback
        video.seconds = await duration(data)
        self._quote(message, quoted)
        return message

    async def build_audio_message(self, data: bytes, ptt: bool = False, quoted=None):
        message = Message()
        audio = message.audioMessage
        await self._upload(audio, data, "audio")
        audio.mimetype = sniff(data, "audio/mpeg")
        audio.ptt = ptt
        audio.seconds = await duration(data)
        self._quote(message, quoted)
        return message

    async def build_sticker_message(self, data: bytes, quoted=None, name="", packname="",
                                    passthrough=False, **_):
        animated = b"ANIM" in data[:64]
        if not passthrough:
            from src.util.sticker import inject_exif

            if data[:4] != b"RIFF":
                image = Image.open(io.BytesIO(data)).convert("RGBA")
                image.thumbnail((512, 512))
                canvas = Image.new("RGBA", (512, 512))
                canvas.paste(image, ((512 - image.width) // 2, (512 - image.height) // 2))
                buf = io.BytesIO()
                canvas.save(buf, "WEBP")
                data = buf.getvalue()
            data = inject_exif(data, packname or "", name or "")
        message = Message()
        sticker = message.stickerMessage
        await self._upload(sticker, data, "sticker")
        sticker.mimetype = "image/webp"
        sticker.isAnimated = animated
        sticker.width = sticker.height = 512
        self._quote(message, quoted)
        return message

    async def sticker_react(self, chat, target, data, wrapped: bool = True) -> SendResult:
        built = data
        if isinstance(data, bytes):
            built = await self.build_sticker_message(data, passthrough=True)
        message = Message()
        link = message.messageContextInfo.messageAssociation
        link.associationType = proto.MessageAssociation.STICKER_ANNOTATION
        key = link.parentMessageKey
        key.remoteJid = str(parse(chat))
        key.id = target.Info.ID
        key.fromMe = target.Info.MessageSource.IsFromMe
        if target.Info.MessageSource.IsGroup:
            key.participant = str(target.Info.MessageSource.Sender)
        holder = message.associatedChildMessage.message if wrapped else message
        holder.stickerMessage.CopyFrom(built.stickerMessage)
        return await self.send_message(chat, message)

    async def send_image(self, to, data, **kw):
        ghost, lids = kw.pop("ghost_mentions", None), kw.pop("mentions_are_lids", False)
        return await self.send_message(to, await self.build_image_message(data, **kw), ghost, lids)

    async def send_video(self, to, data, **kw):
        ghost, lids = kw.pop("ghost_mentions", None), kw.pop("mentions_are_lids", False)
        return await self.send_message(to, await self.build_video_message(data, **kw), ghost, lids)

    async def send_audio(self, to, data, ptt=False, quoted=None):
        return await self.send_message(to, await self.build_audio_message(data, ptt, quoted))

    async def send_sticker(self, to, data, **kw):
        return await self.send_message(to, await self.build_sticker_message(data, **kw))

    async def send_document(self, to, data, caption=None, quoted=None, filename=None,
                            mimetype=None, ghost_mentions=None, mentions_are_lids=False, **_):
        message = Message()
        document = message.documentMessage
        await self._upload(document, data, "document")
        document.fileName = filename or "file"
        document.mimetype = mimetype or mimetypes.guess_type(document.fileName)[0] or "application/octet-stream"
        document.caption = caption or ""
        self._quote(message, quoted)
        return await self.send_message(to, message, ghost_mentions, mentions_are_lids)

    async def build_reaction(self, chat, sender, message_id: str, emoji: str):
        message = Message()
        reaction = message.reactionMessage
        key = reaction.key
        key.remoteJid, key.id = str(parse(chat)), message_id
        own = bool(self.me and parse(sender).User in
                   {j.User for j in (self.me.JID, self.me.LID) if j})
        key.fromMe = own
        if key.remoteJid.endswith("@g.us"):
            key.participant = str(parse(sender))
        reaction.text = emoji
        return message

    def _key(self, chat, sender, message_id: str) -> dict:
        chat, sender = parse(chat), parse(sender)
        own = bool(self.me and sender.User in {j.User for j in (self.me.JID, self.me.LID) if j})
        key = {"remoteJid": str(chat), "id": message_id, "fromMe": own}
        if chat.Server == "g.us":
            key["participant"] = str(sender)
        return key

    async def revoke_message(self, chat, sender, message_id: str):
        return await self.stareys.delete_message(self._key(chat, sender, message_id))

    async def edit_message(self, chat, message_id: str, message):
        text = message.extendedTextMessage.text or message.conversation
        key = {"remoteJid": str(parse(chat)), "id": message_id, "fromMe": True}
        return await self.stareys.edit_message(key, text)

    async def send_chat_presence(self, jid, state: str, *_):
        await self.stareys.send_typing(str(parse(jid)), state == "composing")

    async def clear_chat(self, jid, item) -> None:
        await self.engine.clear_chat(str(parse(jid)), [item])

    async def get_group_info(self, jid):
        meta = await self.engine.socket.group_metadata(str(parse(jid)))
        people = []
        for p in meta.participants:
            main = parse(p.id)
            is_lid = main.Server == "lid"
            phone = parse(p.phone_number) if p.phone_number else (JID("", "") if is_lid else main)
            lid = main if is_lid else (parse(p.lid) if p.lid else JID("", ""))
            if phone and lid:
                self.engine._remember_jid_mapping(str(phone), str(lid))
            people.append(Participant(main, lid, phone, p.admin in ("admin", "superadmin"),
                                      p.admin == "superadmin"))
        return NS(
            JID=parse(meta.id), GroupName=NS(Name=meta.subject or ""), Participants=people,
            GroupTopic=NS(Topic=meta.description or ""), GroupCreated=0,
            GroupEphemeral=NS(DisappearingTimer=meta.ephemeral_duration or 0),
            GroupAnnounce=NS(IsAnnounce=meta.announce), GroupLocked=NS(isLocked=meta.restrict),
            GroupParent=NS(IsParent=False),
        )

    async def update_group_participants(self, group, targets, change: ParticipantChange):
        node = await self.stareys.update_group_participants(
            str(parse(group)), [str(parse(t)) for t in targets], change.value)
        results = []
        for child in getattr(node, "content", None) or []:
            for item in getattr(child, "content", None) or []:
                code = int(item.attrs.get("error", 0) or 0)
                results.append(NS(Error=code))
        return results

    async def get_group_invite_link(self, group, revoke: bool = False) -> str:
        jid = str(parse(group))
        call = self.engine.revoke_group_invite if revoke else self.engine.group_invite_code
        code = await call(jid)
        if not code:
            raise RuntimeError("tidak bisa mengambil link undangan")
        return f"https://chat.whatsapp.com/{code}"

    async def set_group_name(self, group, text: str):
        return await self.stareys.update_group_subject(str(parse(group)), text)

    async def set_group_topic(self, group, _old, _new, text: str):
        return await self.stareys.update_group_description(str(parse(group)), text)

    async def set_group_photo(self, group, data):
        return await self.stareys.update_profile_picture(str(parse(group)), data)

    async def leave_group(self, group):
        return await self.stareys.leave_group(str(parse(group)))

    async def create_group(self, name: str, targets: list):
        return await self.engine.create_group(name, [str(parse(t)) for t in targets])

    async def download_any(self, message) -> bytes:
        return await self.engine.download_message_media(message)

    async def get_user_info(self, jid):
        target = str(parse(jid))
        found = await self.engine.fetch_status(target)
        return [NS(UserInfo=NS(Status=found.get(target) or ""))]

    async def get_profile_picture(self, jid):
        return NS(URL=await self.engine.profile_picture_url(str(parse(jid)), picture_type="image"))

    async def get_business_profile(self, jid):
        data = await self.engine.get_business_profile(str(parse(jid))) or {}
        site = data.get("website")
        return NS(description=data.get("description") or "", category=data.get("category") or "",
                  email=data.get("email") or "",
                  website=", ".join(site) if isinstance(site, list) else site or "")

    async def reject_call(self, caller, call_id: str):
        await self.engine.reject_call(call_id, str(parse(caller)))


def __getattr__(name: str):
    found = getattr(proto.Message, name, None)
    if found is None:
        raise AttributeError(name)
    return found

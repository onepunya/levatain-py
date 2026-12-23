"""Sticker Audio — gabung gambar/stiker + audio/VN (port MD saudio.js via Neonize)."""
from __future__ import annotations

import asyncio
import io
import os
import time
from collections import OrderedDict

from PIL import Image

from src.core.plugin import plugin
from src.media.mediaLimit import assert_buffer_under_limit
from src.util.logger import logger
from src.util.sticker import make_sticker
from src.wa.jid import to_jid
from src.wa.messages import msg
from src.wa.sock import as_media_message, get_quoted_message, media_message, unwrap_message

SESSION_TTL = 5 * 60
SESSION_CAP = 10
_SESSIONS: OrderedDict[str, dict] = OrderedDict()

HELP = (
    "🔊 *STICKER AUDIO*\n\n"
    "*Sekali tembak:*\n"
    "• Reply audio/VN, lalu kirim gambar dengan caption `.saudio`\n"
    "• Reply gambar/stiker, lalu kirim `.saudio` (reply ke audio)\n\n"
    "*2 langkah:*\n"
    "1) Reply gambar/stiker + `.saudio`\n"
    "2) Reply audio/VN + `.saudio`\n\n"
    "`.saudio reset` → buang sesi tersimpan"
)


def _get_session(sid: str) -> dict | None:
    data = _SESSIONS.get(sid)
    if not data:
        return None
    if time.time() - data.get("ts", 0) > SESSION_TTL:
        _SESSIONS.pop(sid, None)
        return None
    return data


def _set_session(sid: str, data: dict) -> None:
    while len(_SESSIONS) >= SESSION_CAP and sid not in _SESSIONS:
        _SESSIONS.popitem(last=False)
    data["ts"] = time.time()
    _SESSIONS[sid] = data
    _SESSIONS.move_to_end(sid)


def _clear_session(sid: str) -> None:
    _SESSIONS.pop(sid, None)


def _media_from_inner(inner, kinds: tuple[str, ...]):
    if inner is None:
        return None
    from src.wa.sock import MEDIA_KEYS

    for kind in kinds:
        key = MEDIA_KEYS.get(kind, f"{kind}Message")
        found = getattr(inner, key, None)
        if found is not None and found.ListFields():
            return {"media": found, "type": kind}
    return None


async def _download_part(sock, part) -> dict | None:
    if not part:
        return None
    data = await sock.client.download_any(as_media_message(part["type"], part["media"]))
    mimetype = getattr(part["media"], "mimetype", "") or ""
    return {"buffer": data, "type": part["type"], "mimetype": mimetype}


async def _to_opus(data: bytes) -> bytes:
    if len(data) >= 4 and data[:4] == b"OggS":
        return data
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in.bin"
        dst = Path(tmp) / "out.ogg"
        src.write_bytes(data)
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg",
            "-y",
            "-i",
            str(src),
            "-vn",
            "-c:a",
            "libopus",
            "-b:a",
            "64k",
            "-ac",
            "1",
            "-ar",
            "48000",
            "-map_metadata",
            "-1",
            "-f",
            "ogg",
            str(dst),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        _, err = await asyncio.wait_for(proc.communicate(), 90)
        if proc.returncode != 0 or not dst.exists():
            raise RuntimeError((err or b"").decode("utf-8", errors="replace")[:200] or "ffmpeg opus gagal")
        return dst.read_bytes()


def _is_webp(buf: bytes) -> bool:
    return len(buf) >= 12 and buf[:4] == b"RIFF" and buf[8:12] == b"WEBP"


async def _to_webp(buf: bytes, mimetype: str = "") -> bytes:
    if _is_webp(buf):
        return buf
    kind = "image"
    low = (mimetype or "").lower()
    if "video" in low or "gif" in low:
        kind = "video"
    return await make_sticker(buf, sticker_type=kind, mimetype=mimetype or "", mode="orig")


async def _send_audio_sticker(sock, jid, audio_buf: bytes, visual_buf: bytes):
    client = getattr(sock, "client", None) or sock
    if not hasattr(client, "build_sticker_message") or not hasattr(client, "build_audio_message"):
        raise RuntimeError("Client Neonize tidak mendukung build_sticker/build_audio")

    opus = await _to_opus(audio_buf)
    webp = await _to_webp(visual_buf)
    assert_buffer_under_limit(opus, "upload")
    assert_buffer_under_limit(webp, "upload")

    # Neonize aioze: build_audio_message/build_sticker_message adalah coroutine.
    audio_msg = await client.build_audio_message(opus, ptt=False)
    sticker_msg = await client.build_sticker_message(webp, passthrough=True)
    if not sticker_msg.HasField("stickerMessage"):
        raise RuntimeError("build_sticker_message tidak mengisi stickerMessage")
    if not audio_msg.HasField("audioMessage"):
        raise RuntimeError("build_audio_message tidak mengisi audioMessage")

    # WA hanya memutar audio pada sticker bila dikirim lewat field 134
    # (audioStickerMessage / FutureProofMessage), sama seperti versi MD.
    from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import FutureProofMessage, Message

    now = int(time.time())
    audio = audio_msg.audioMessage
    audio.mimetype = "audio/ogg; codecs=opus"
    audio.mediaKeyTimestamp = now

    sticker = sticker_msg.stickerMessage
    sticker.mimetype = "image/webp"
    sticker.mediaKeyTimestamp = now
    sticker.stickerSentTS = now * 1000
    with Image.open(io.BytesIO(webp)) as picture:
        sticker.width, sticker.height = picture.size
        sticker.isAnimated = bool(getattr(picture, "is_animated", False))
    # Penanda yang dipakai MD supaya WhatsApp menampilkan stiker beraudio.
    sticker.contextInfo.experienceIDs.append(13001)
    sticker.audioMessage.CopyFrom(audio)

    # Nama field protobuf: mediaKeyDomain (1) dan e2EeMediaKey (2), bukan mediaKey.
    audio_key = bytes(sticker.audioMessage.mediaKey)
    sticker_key = bytes(sticker.mediaKey)
    if audio_key:
        domain = sticker.audioMessage.contextInfo.mediaDomainInfo
        domain.mediaKeyDomain = 1
        domain.e2EeMediaKey = audio_key
    if sticker_key:
        domain = sticker.contextInfo.mediaDomainInfo
        domain.mediaKeyDomain = 1
        domain.e2EeMediaKey = sticker_key

    payload = Message(audioStickerMessage=FutureProofMessage(message=Message(stickerMessage=sticker)))
    payload.messageContextInfo.messageSecret = os.urandom(32)
    target = to_jid(jid)
    return await client.send_message(target, payload)


async def run(sock, ctx):
    arg = (ctx.raw_args or "").strip().lower()
    sid = ctx.primary_id or ctx.sender or "unknown"

    if arg in ("reset", "del", "hapus", "cancel", "batal"):
        _clear_session(sid)
        await ctx.reply("🧹 Sesi sticker audio dihapus.")
        return

    inner = unwrap_message(ctx.raw.Message) if getattr(ctx.raw, "Message", None) is not None else None
    quoted_inner = unwrap_message(get_quoted_message(ctx.raw))

    current_visual = _media_from_inner(inner, ("image", "sticker"))
    current_audio = _media_from_inner(inner, ("audio",))
    quoted_visual = _media_from_inner(quoted_inner, ("image", "sticker"))
    quoted_audio = _media_from_inner(quoted_inner, ("audio",))

    visual_part = current_visual or quoted_visual
    audio_part = current_audio or quoted_audio

    visual = await _download_part(sock, visual_part) if visual_part else None
    if visual is None and quoted_visual:
        # Quoted media sering kehilangan URL; ctx.download bisa ambil dari cache.
        visual = await ctx.download("image", "sticker")
    audio = await _download_part(sock, audio_part) if audio_part else None
    if audio is None and quoted_audio:
        audio = await ctx.download("audio")

    session = _get_session(sid) or {}

    visual_buf = visual["buffer"] if visual else session.get("visual_buf")
    visual_mime = (visual.get("mimetype") if visual else None) or session.get("visual_mime") or ""
    audio_buf = audio["buffer"] if audio else session.get("audio_buf")

    if visual and not audio_buf:
        _set_session(
            sid,
            {
                "visual_buf": visual["buffer"],
                "visual_mime": visual.get("mimetype") or "",
                "audio_buf": session.get("audio_buf"),
            },
        )
        if session.get("audio_buf"):
            audio_buf = session["audio_buf"]
        else:
            await ctx.reply(
                "✅ Gambar/stiker tersimpan. Sekarang reply *audio/VN* dengan `.saudio`.\n⏳ Sesi berlaku 5 menit."
            )
            return

    if audio and not visual_buf:
        _set_session(
            sid,
            {
                "audio_buf": audio["buffer"],
                "visual_buf": session.get("visual_buf"),
                "visual_mime": session.get("visual_mime"),
            },
        )
        if session.get("visual_buf"):
            visual_buf = session["visual_buf"]
            visual_mime = session.get("visual_mime") or ""
        else:
            await ctx.reply(
                "✅ Audio tersimpan. Sekarang reply/kirim *gambar atau stiker* dengan `.saudio`.\n⏳ Sesi berlaku 5 menit."
            )
            return

    if not visual_buf or not audio_buf:
        await ctx.reply(HELP)
        return

    await ctx.react("⏳")
    try:
        await _send_audio_sticker(sock, ctx.chat, audio_buf, visual_buf)
        _clear_session(sid)
        await ctx.react("✅")
    except Exception as exc:
        logger.error(f"[saudio] {exc}")
        await ctx.react("❎")
        await ctx.reply("❌ Gagal bikin Sticker Audio:\n" + str(exc)[:300])


PLUGIN = (
    plugin("saudio", "stickeraudio", "sa")
    .in_("tools")
    .desc("Gabungin gambar/stiker + audio jadi Sticker Audio")
    .prefix_only()
    .cooldown(5)
    .signal(
        "User asks to combine an image or sticker with an audio into an audio sticker",
        ["saudio", "bikin sticker audio", "sticker audio"],
    )
    .run(run)
)

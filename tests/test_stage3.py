import asyncio
import io
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PIL import Image
from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import (
    ContextInfo,
    ExtendedTextMessage,
    ImageMessage,
    Message,
    StickerMessage,
)

from src.config import load_settings, set_config
from src.core.handler import handler
from src.core.loader import load_plugins, plugins
from src.runtime.scheduler import format_gempa
from src.storage import db as dbmod
from src.util.sticker import inject_exif, make_sticker, parse_sticker_mode
from test_engine import FakeSock, make_event

PASSED = 0
FAILED = 0


def check(name, condition, detail=""):
    global PASSED, FAILED
    if condition:
        PASSED += 1
        print(f"PASS {name}")
    else:
        FAILED += 1
        print(f"FAIL {name} {detail}")


class MediaSock(FakeSock):
    def __init__(self, settings, media: bytes = b""):
        super().__init__(settings)
        self.media = media
        self.client = SimpleNamespace(download_any=self._download)

    async def _download(self, media):
        return self.media

    async def send_presence_update(self, state, jid):
        return None


def make_media_event(caption, field, sender="628111111111", group=False, msg_id="MEDIA1"):
    from neonize.proto.Neonize_pb2 import Message as MessageEv, MessageInfo, MessageSource
    from neonize.utils import build_jid

    chat = build_jid("1203630001", "g.us") if group else build_jid(sender, "s.whatsapp.net")
    sender_jid = build_jid(sender, "s.whatsapp.net")
    source = MessageSource(Chat=chat, Sender=sender_jid, SenderAlt=sender_jid, IsFromMe=False, IsGroup=group)
    value = (
        StickerMessage(fileSHA256=b"\x00" * 32)
        if field == "stickerMessage"
        else ImageMessage(mimetype="image/png", caption=caption)
    )
    inner = Message(**{field: value})
    return MessageEv(
        Info=MessageInfo(MessageSource=source, ID=msg_id, Pushname="Tester", Timestamp=0),
        Message=inner,
    )


async def main():
    tmp = Path(tempfile.mkdtemp())
    base = Path(tempfile.mkdtemp())
    settings = load_settings(ROOT)
    settings = replace(
        settings,
        base_dir=base,
        database_path=tmp / "db.json",
        owner_number="628111111111",
        owner_numbers=("628111111111",),
        owner_lid="",
        pairing_mode="qr",
        pairing_number="",
        praise_target="",
        bot_mode="public",
        plugins_dir=ROOT / "plugins",
    )
    set_config(settings)
    dbmod.reset_db_cache()
    counters = load_plugins(settings.plugins_dir)
    check("plugins load", counters["fail"] == 0 and len(plugins) >= 90, f"{len(plugins)} cmds, {counters}")

    png = io.BytesIO()
    Image.new("RGB", (300, 200), (200, 30, 30)).save(png, format="PNG")
    png_bytes = png.getvalue()

    sock = MediaSock(settings, png_bytes)
    db = await dbmod.load_db()
    db["settings"]["praiseGate"] = {"enabled": False, "target": ""}

    sticker = await make_sticker(png_bytes, pack="Pack", author="Author", mode="fit")
    check(
        "sticker webp + exif",
        sticker[:4] == b"RIFF" and sticker[8:12] == b"WEBP" and b"EXIF" in sticker and b"Author" in sticker,
        str(sticker[:16]),
    )
    check("parse sticker mode", parse_sticker_mode("-crop") == "crop" and parse_sticker_mode("fit") == "fit")

    sock.sent.clear()
    await handler(sock, make_media_event("!sticker", "imageMessage"))
    check(
        "sticker command",
        sock.sent and isinstance(sock.sent[-1][1].get("sticker"), bytes) and sock.sent[-1][1]["sticker"][:4] == b"RIFF",
        str(sock.sent[-1:]),
    )

    sock.sent.clear()
    await handler(sock, make_media_event("!smeme atas | bawah", "imageMessage"))
    check("smeme", sock.sent and isinstance(sock.sent[-1][1].get("sticker"), bytes), str(sock.sent[-1:]))

    sock.sent.clear()
    await handler(sock, make_media_event("!swm", "imageMessage"))
    check("swm usage", sock.sent and "author name" in sock.sent[-1][1]["text"], str(sock.sent[-1:]))

    sock.media = sticker
    sock.sent.clear()
    toimg_ctx = ContextInfo(
        quotedMessage=Message(stickerMessage=StickerMessage(fileSHA256=b"\x00" * 32)),
        stanzaID="Q0",
        participant="628111111111@s.whatsapp.net",
    )
    toimg_ev = make_event("!toimg", sender="628111111111", msg_id="TI1")
    toimg_ev.Message.CopyFrom(
        Message(extendedTextMessage=ExtendedTextMessage(text="!toimg", contextInfo=toimg_ctx))
    )
    await handler(sock, toimg_ev)
    check("toimg", sock.sent and sock.sent[-1][1].get("image") == sticker, str(sock.sent[-1:]))

    sock.sent.clear()
    await handler(sock, make_event("!tourl", sender="628111111111"))
    check("tourl needs media", sock.sent and "media" in sock.sent[-1][1]["text"].lower(), str(sock.sent[-1:]))

    sock.sent.clear()
    await handler(sock, make_event("!setplan 628222222222 pro", sender="628111111111"))
    db = await dbmod.load_db()
    user = db["users"].get("628222222222@s.whatsapp.net")
    check("setplan", user and user.get("plan") == "pro" and sock.sent and "Pro" in sock.sent[-1][1]["text"], str(sock.sent[-1:]))

    sock.sent.clear()
    await handler(sock, make_event("!setplan 628222222222 pro", sender="628222222222"))
    check("setplan owner only", sock.sent and "Owner only" in sock.sent[-1][1]["text"], str(sock.sent[-1:]))

    sock.sent.clear()
    await handler(sock, make_event("!jail on", sender="628111111111"))
    db = await dbmod.load_db()
    check(
        "jail on",
        db["settings"]["praiseGate"]["enabled"] is True and sock.sent and "AKTIF" in sock.sent[-1][1]["text"],
        str(sock.sent[-1:]),
    )

    sock.sent.clear()
    await handler(sock, make_event("!writefile notes/n.txt\nhalo dunia", sender="628111111111"))
    check("writefile", (base / "notes" / "n.txt").read_text() == "halo dunia" and sock.sent, str(sock.sent[-1:]))
    sock.sent.clear()
    await handler(sock, make_event("!readfile notes/n.txt", sender="628111111111"))
    check("readfile", sock.sent and "halo dunia" in sock.sent[-1][1]["text"], str(sock.sent[-1:]))
    sock.sent.clear()
    await handler(sock, make_event("!listdir notes", sender="628111111111"))
    check("listdir", sock.sent and "n.txt" in sock.sent[-1][1]["text"], str(sock.sent[-1:]))
    sock.sent.clear()
    await handler(sock, make_event("!readfile ../outside.txt", sender="628111111111"))
    check("readfile escape blocked", sock.sent and "❌" in sock.sent[-1][1]["text"], str(sock.sent[-1:]))
    sock.sent.clear()
    await handler(sock, make_event("!deletefile notes/n.txt", sender="628111111111"))
    check("deletefile", not (base / "notes" / "n.txt").exists() and sock.sent, str(sock.sent[-1:]))

    sock.sent.clear()
    await handler(sock, make_event("!reload", sender="628111111111"))
    check("reload", sock.sent and "Reload done" in sock.sent[-1][1]["text"], str(sock.sent[-1:]))

    sock.sent.clear()
    await handler(sock, make_event("!maintenance", sender="628111111111"))
    db = await dbmod.load_db()
    check("maintenance toggle", db["settings"].get("maintenance") is True and sock.sent, str(sock.sent[-1:]))
    db["settings"]["maintenance"] = False
    await dbmod.save_db()

    digest = bytes.fromhex("aabbcc")
    reply_raw = Message(conversation="stiker")
    quote_msg = Message(stickerMessage=StickerMessage(fileSHA256=digest))
    ctx_info = ContextInfo(quotedMessage=quote_msg, stanzaID="Q1", participant="628111111111@s.whatsapp.net")
    text_inner = Message(extendedTextMessage=ExtendedTextMessage(text="!setsticker ping", contextInfo=ctx_info))
    ev = make_event("!setsticker ping", sender="628111111111", msg_id="SS1")
    ev.Message.CopyFrom(text_inner)
    sock.sent.clear()
    await handler(sock, ev)
    db = await dbmod.load_db()
    check(
        "setsticker register",
        db["settings"].get("stickerCmds", {}).get("aabbcc") == "ping" and sock.sent and ".ping" in sock.sent[-1][1]["text"],
        str(sock.sent[-1:]),
    )

    sticker_cmd_ev = make_event("", sender="628111111111", msg_id="SS2")
    sticker_cmd_ev.Message.CopyFrom(Message(stickerMessage=StickerMessage(fileSHA256=digest)))
    sock.sent.clear()
    await handler(sock, sticker_cmd_ev)
    check("sticker trigger command", sock.sent and "ms" in sock.sent[-1][1].get("text", ""), str(sock.sent[-1:]))

    gempa = format_gempa({"Tanggal": "22 Des", "Jam": "10:00", "Wilayah": "Laut", "Magnitude": "5.1"})
    check("gempa format", "Magnitudo: 5.1" in gempa, gempa)

    injected = inject_exif(sticker, "P2", "A2")
    check("inject exif single", injected.count(b"EXIF") == 1 and b"P2" in injected)

    print(f"\n{PASSED}/{PASSED + FAILED} passed")
    return 0 if FAILED == 0 else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))

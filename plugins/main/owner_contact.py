import asyncio
import base64
import os
import time
from io import BytesIO

import httpx
from google.protobuf.json_format import ParseDict
from src.wa.compat import ContactMessage, ContextInfo, Message
from PIL import Image, ImageOps

from src.core.plugin import plugin
from src.util.logger import logger

DEFAULT_NAME = "⦮FoxY⦯ ⟆ | onepunya.my.id"
DEFAULT_PHOTO = "https://raw.githubusercontent.com/onepunya/animes/refs/heads/main/watermark-removed-47041.png"
DEFAULT_DESC = (
    "🚀 PRONET | LNS.NET ᯤ 🚀\n\n"
    "Cari internet stabil, cepat & murah? Nikmati PROMO GRATIS PEMASANGAN WiFi Rumahan!\n"
    "\u200bHanya mulai Rp120rb/bulan, bebas internetan tanpa kuota s/d 3/4 HP. "
    "Tersedia juga WiFi Voucher harian super murah mulai dari Rp2.000 aja (durasi 5 jam).\n\n"
    "\u200bYuk pasang sekarang!"
)


def _square_jpeg(data: bytes) -> str:
    image = ImageOps.fit(Image.open(BytesIO(data)).convert("RGB"), (96, 96))
    out = BytesIO()
    image.save(out, format="JPEG", quality=85)
    return base64.b64encode(out.getvalue()).decode()


async def _photo(url: str) -> str:
    if not url:
        return ""
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
            response = await client.get(url)
        response.raise_for_status()
        return await asyncio.to_thread(_square_jpeg, response.content)
    except Exception as exc:
        logger.warn(f"[owner] foto gagal: {exc}")
        return ""


def _build(settings, photo: str = "") -> Message:
    number = settings.owner_number
    lid = settings.owner_lid
    name = os.environ.get("OWNER_NAME", "").strip() or DEFAULT_NAME
    lines = [
        "BEGIN:VCARD",
        "VERSION:3.0",
        "N:;;;;",
        f"FN:{name}",
        f"item1.TEL;waid={number}:+{number}",
        "item1.X-ABLabel:Ponsel",
    ]
    if photo:
        lines.append(f"PHOTO;BASE64:{photo}")
    description = os.environ.get("OWNER_DESC", "").replace("\\n", "\n").strip() or DEFAULT_DESC
    lines += [f"X-WA-BIZ-DESCRIPTION:{description}", f"X-WA-BIZ-NAME:{name}"]
    if lid:
        lines.append(f"X-WA-LID:{lid}")
    lines.append("END:VCARD")

    info = ParseDict(
        {
            "businessInteractionPills": {
                "businessJID": f"{lid}@lid" if lid else f"{number}@s.whatsapp.net",
                "pills": [{"pillType": kind} for kind in ("CHAT", "SHOP", "OFFERS", "ABOUT")],
                "entryPoint": "CONTACT_CARD_SHARING",
                "unauthenticatedBusinessMetadata": {
                    "businessName": name,
                    "businessCategory": os.environ.get("OWNER_CATEGORY", "").strip() or "Bisnis lain",
                    "businessIsOpen": True,
                    "businessIsOpenSnapshotMS": int(time.time() * 1000),
                },
            }
        },
        ContextInfo(),
        ignore_unknown_fields=True,
    )
    card = ContactMessage(displayName=name, vcard="\n".join(lines), contextInfo=info)
    return Message(contactMessage=card)


async def run(sock, ctx):
    if not ctx.settings.owner_number:
        await ctx.reply("OWNER_NUMBER belum diisi di .env")
        return
    url = os.environ.get("OWNER_PHOTO", "").strip() or os.environ.get("BOT_THUMB", "").strip() or DEFAULT_PHOTO
    await sock.client.send_message(ctx.from_jid, _build(ctx.settings, await _photo(url or DEFAULT_PHOTO)))


PLUGIN = (
    plugin("owner", "creator")
    .in_("main")
    .desc("Kirim kontak owner bot")
    .prefix_only()
    .run(run)
)

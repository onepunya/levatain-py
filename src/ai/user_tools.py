import asyncio
import os
import random
from pathlib import Path

from src.ai import memory
from src.ai.tools import root, split_first, tool
from src.config import config_ref
from src.limits.limit import check_and_consume
from src.storage.db import save_db
from src.wa.jid import jid_number, jid_to_string, parse_jid

PICTURE_WORDS = {"pp", "foto", "photo", "picture"}
PRESERVE = (
    "Keep the exact same character from the reference image: same face, red eyes, brown hair, black top hat, "
    "black gothic dress with red roses, black gloves and boots, and the same anime illustration style. "
    "Change only the pose, expression and scene described below."
)


def _target(ctx: dict, text: str) -> str:
    base = ctx.get("plugin_ctx")
    if base is None:
        raise ValueError("user_info hanya tersedia di chat.")
    if text.lower() == "me":
        return ctx["primary_id"]
    digits = "".join(c for c in text if c.isdigit())
    mentioned = base.mentioned_jid or []
    if digits and ctx.get("is_owner") and not text.startswith("@"):
        return f"{digits}@s.whatsapp.net"
    if text.startswith("@"):
        match = next((m for m in mentioned if jid_number(m) == digits), None)
        if match:
            return str(match)
    if base.quoted and not base.quoted.get("fromMe"):
        return str(base.quoted["sender"])
    others = [m for m in mentioned if jid_number(m) not in base.bot_nums]
    if others:
        return str(others[0])
    raise ValueError("Target tidak jelas. Minta user reply atau mention orangnya.")


@tool(
    "user_info",
    "Look up a person in this chat. Line 1 target (empty = replied user, 'me', @mention), line 2 'pp' to send their profile picture",
    aliases=("whois", "profil"),
    owner_only=False,
    untrusted=True,
)
async def user_info(args, ctx):
    target, option = split_first(args)
    if target.lower() in PICTURE_WORDS:
        target, option = "", target
    base = ctx.get("plugin_ctx")
    jid = jid_to_string(parse_jid(_target(ctx, target)))
    number = jid_number(jid)
    user = base.db.get("users", {}).get(jid) or next(
        (u for u in base.db.get("users", {}).values() if jid_number(u.get("jid") or u.get("lid") or "") == number), None
    )
    lines = [f"Nama: {(user or {}).get('name') or 'belum dikenal bot'}"]
    if ctx.get("is_owner"):
        lines.append(f"Nomor/ID: {number}")
    member = next((p for p in base.participants or [] if jid_number(p.JID) == number), None)
    if member is not None:
        lines.append(f"Peran grup: {'admin' if member.IsAdmin or member.IsSuperAdmin else 'member'}")
    lines.append(f"Bio: {await ctx['sock'].get_about(jid) or '(kosong/disembunyikan)'}")
    if user:
        lines.append(
            f"Data bot: {'terdaftar' if user.get('registered') else 'belum terdaftar'}, "
            f"plan {user.get('plan') or 'free'}, {user.get('hit', 0)} command"
        )
    picture = await ctx["sock"].get_avatar_url(jid)
    if option.lower() in PICTURE_WORDS and picture:
        await ctx["sock"].send_message(ctx["chat"], {"image": picture})
        lines.append("Foto profil sudah dikirim.")
    else:
        lines.append(f"Foto profil: {'ada' if picture else 'tidak tersedia'}")
    return "\n".join(lines)


@tool(
    "lev_photo",
    "Send a new AI-edited photo of the bot character itself. args: pose/scene in English (optional)",
    aliases=("pap", "selfie"),
    owner_only=False,
)
async def lev_photo(args, ctx):
    from plugins.ai.editimage import BLOCKED, edit

    scene = " ".join(args.split())[:300]
    if BLOCKED.search(scene):
        raise PermissionError("Pose seperti itu tidak diizinkan.")
    keys = config_ref().magic_hour_keys
    if not keys:
        raise ValueError("MAGICHOUR_KEY belum diisi.")
    avatar = Path(os.environ.get("LEV_AVATAR_PATH") or root() / "assets" / "avatar.jpg")
    data = await asyncio.to_thread(avatar.read_bytes)
    base = ctx.get("plugin_ctx")
    if base is not None:
        limit = await check_and_consume(base.user, "editimage", ctx.get("is_owner"))
        if not limit["ok"]:
            raise PermissionError("Limit user habis.")
        await save_db()
    prompt = f"{PRESERVE} Pose and scene: {scene or 'standing confidently, gentle smile, holding a red rose'}."
    url = await edit(data, "image/jpeg", prompt, random.choice(keys))
    await ctx["sock"].send_message(ctx["chat"], {"image": url, "caption": f"📸 {config_ref().bot_persona}"})
    return "✅ Foto sudah dikirim. Konfirmasi singkat saja."

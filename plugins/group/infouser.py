from datetime import datetime

from src.core.plugin import plugin
from src.wa.card import send_card
from src.wa.jid import find_participant, jid_number, jid_to_string
from src.wa.sock import parse_jid


def _admin_label(participant) -> str:
    if participant is None:
        return "👤 Member"
    if getattr(participant, "IsSuperAdmin", False):
        return "👑 Super Admin"
    if getattr(participant, "IsAdmin", False):
        return "🛡️ Admin"
    return "👤 Member"


async def run(sock, ctx):
    target = ctx.target(allow_number=False)
    target_id = jid_to_string(target["id"]) if target else jid_to_string(ctx.primary_id)
    participant = (
        find_participant(ctx.participants, target_id) if ctx.is_group else None
    )
    lookup = None
    if participant is not None:
        phone = getattr(participant, "PhoneNumber", None)
        lookup = (
            jid_to_string(phone)
            if phone is not None and phone.User
            else jid_to_string(participant.JID)
        )
    lookup = lookup or target_id
    user_db = (
        ctx.gdb.get("users", {}).get(target_id)
        or ctx.gdb.get("users", {}).get(lookup)
        or {}
    )
    about = await sock.get_about(lookup) or "-"
    jid_display = "-"
    if participant is not None:
        phone = getattr(participant, "PhoneNumber", None)
        jid_display = (
            jid_to_string(phone)
            if phone is not None and phone.User
            else jid_to_string(participant.JID)
        )
    elif target_id.endswith("@s.whatsapp.net"):
        jid_display = target_id
    lid_display = "-"
    if (
        participant is not None
        and getattr(participant, "LID", None)
        and participant.LID.User
    ):
        lid_display = jid_to_string(participant.LID)
    elif target_id.endswith("@lid"):
        lid_display = target_id
    elif user_db.get("lid"):
        lid_display = user_db["lid"]
    name = user_db.get("name") or ctx.pushname or "User"
    last_chat = user_db.get("lastChat")
    rows = [
        ["JID", jid_display],
        ["LID", lid_display],
    ]
    if ctx.is_group:
        rows.append(["Role", _admin_label(participant)])
    rows += [
        ["Status/Bio", about],
        ["Bot Chats", str(user_db.get("hit", 0))],
        ["Warn", str(user_db.get("warns", 0))],
        [
            "Banned",
            (
                f"🚫 Yes ({user_db.get('bannedReason') or '-'})"
                if user_db.get("banned")
                else "✅ No"
            ),
        ],
        [
            "Last Chat",
            (
                datetime.fromtimestamp(last_chat / 1000).strftime("%Y-%m-%d %H:%M")
                if last_chat
                else "-"
            ),
        ],
    ]
    await send_card(
        sock, ctx.chat, rows, title=f"👤 {name}", subtitle="User Info", raw=ctx.raw
    )


PLUGIN = (
    plugin("infouser", "whois", "userinfo")
    .in_("group")
    .desc("View user/member info")
    .prefix_only()
    .signal(
        "User asks to info member/user", ["infouser @user", "whois", "cek profil ini"]
    )
    .run(run)
)

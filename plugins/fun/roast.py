import re
import time

from src.ai.client import chat
from src.core.plugin import plugin
from src.wa.messages import msg
from src.wa.jid import find_participant, jid_number, jid_to_string

LEVELS = {
    "hard": "Sharp and biting sarcasm.",
    "medium": "Spicy, specific group banter.",
    "soft": "Light and clever teasing, never cruel.",
}
USAGE = "🔥 *Roast*\n\nTag or reply to someone:\n• *.roast @user*\n• *.roast hard @user*\n• *.roast @user always busy*"


def _activity(slot) -> str:
    if not slot or not slot.get("count"):
        return "No tracked group messages yet (bot only counts after this feature was added)."
    now = time.time() * 1000
    count = slot["count"]
    last = (
        max(0, int((now - slot["lastAt"]) // 86_400_000))
        if slot.get("lastAt")
        else None
    )
    parts = [f"~{count} tracked messages in this group"]
    if slot.get("firstAt"):
        parts.append(
            f"first seen ~{max(0, int((now - slot['firstAt']) // 86_400_000))}d ago"
        )
    if last is not None:
        parts.append(
            {0: "last message today", 1: "last message yesterday"}.get(
                last, f"last message ~{last}d ago"
            )
        )
    if count < 20 and last is not None and last >= 14:
        parts.append("mostly silent / spectator vibe")
    if count >= 80:
        parts.append("often shows up in chat")
    return "; ".join(parts)


def _tenure(slot) -> str:
    if not slot or not slot.get("firstAt"):
        return "tenure unknown"
    days = int((time.time() * 1000 - slot["firstAt"]) // 86_400_000)
    if days <= 7:
        return f"newish member (~{days}d tracked)"
    if days <= 60:
        return f"been around ~{days} days"
    return f"long-time presence (~{days // 30} months tracked)"


def _system(level: str) -> str:
    return " ".join(
        [
            "Kamu penulis roast untuk grup WhatsApp.",
            "WAJIB menulis SELURUH isi roast dalam Bahasa Indonesia gaul/sehari-hari. Jangan campur kalimat penuh bahasa Inggris. Nama orang/merek boleh tetap seperti aslinya.",
            LEVELS[level],
            "Pakai HANYA data yang diberikan. Utamakan sindiran spesifik: status WA, bio bisnis, aktivitas (penonton vs aktif), member baru vs lama, nama, pemakaian bot.",
            "Struktur: 2–5 kalimat pendek. Observasi → dilebih-lebihkan → punchline.",
            'Jangan mengarang kejahatan, penipuan, atau klaim medis. Jangan puji di akhir. Tanpa hashtag. Tanpa pembuka seperti "Berikut roastnya".',
            "Kalau datanya tipis, fokus ke kebiasaan chat/penonton, tetap konkret.",
            "Output teks biasa saja, tanpa markdown berlebihan.",
        ]
    )


async def run(sock, ctx):
    found = ctx.target(allow_number=False)
    if not found:
        await ctx.reply(USAGE)
        return
    target = jid_to_string(found["id"])
    body = ctx.raw_args
    level = (
        "hard"
        if re.search(r"\bhard\b", body, re.I)
        else "soft" if re.search(r"\bsoft\b", body, re.I) else "medium"
    )
    reason = " ".join(
        re.sub(r"@\d+|\b(hard|soft|medium)\b", " ", body, flags=re.I).split()
    )[:200]
    is_self = jid_number(target) == jid_number(ctx.primary_id)
    person = find_participant(ctx.participants, target) if ctx.is_group else None
    lookup = target
    if person is not None and person.PhoneNumber.User:
        lookup = jid_to_string(person.PhoneNumber)
    users = ctx.db.get("users", {})
    user = users.get(target) or users.get(lookup) or {}
    name = (
        user.get("name")
        or user.get("username")
        or (ctx.pushname if is_self else None)
        or f"User {jid_number(lookup)[-4:]}"
    )
    activity = (ctx.grp or {}).get("activity", {}) if ctx.is_group else {}
    slot = activity.get(target) or activity.get(lookup)

    await ctx.typing()
    await ctx.reply("🔥 Gathering profile signals & cooking the roast...")
    about = await sock.get_about(lookup)
    biz = await sock.get_business(lookup)
    avatar = await sock.get_avatar_url(lookup)

    lines = [f"Display name: {name}"]
    if is_self:
        lines.append("Note: they asked to roast themselves.")
    if ctx.is_group:
        role = (
            "superadmin"
            if person is not None and person.IsSuperAdmin
            else "admin" if person is not None and person.IsAdmin else "member"
        )
        lines += [f"Group role: {role}", f"Membership signal: {_tenure(slot)}"]
    lines.append(f"Group activity: {_activity(slot)}")
    if user.get("hit"):
        lines.append(f"Bot command usage (global): {user['hit']} hits")
    if user.get("lastChat"):
        lines.append(
            f"Last bot interaction: ~{int((time.time() * 1000 - user['lastChat']) // 86_400_000)}d ago"
        )
    lines.append(
        f'WhatsApp About/status: "{about}"'
        if about
        else "WhatsApp About/status: empty or hidden"
    )
    if biz:
        for label, key in (
            ("description", "description"),
            ("category", "category"),
            ("website", "website"),
        ):
            if biz.get(key):
                lines.append(f"Business {label}: {biz[key]}")
    else:
        lines.append("Business profile: none / not available")
    lines.append(
        "Profile picture: set (do NOT body-shame)"
        if avatar
        else "Profile picture: default / none"
    )
    lines.append(
        "Phone number: visible on WhatsApp JID"
        if lookup.endswith("@s.whatsapp.net")
        else "Phone number: hidden (LID / privacy)"
    )
    if reason:
        lines.append(f"Extra roast angle from requester: {reason}")
    lines.append(f"Intensity requested: {level}")

    try:
        prompt = (
            "Buat roast orang ini. Tulis SEMUA kalimat roast dalam Bahasa Indonesia.\n\n"
            + "\n".join(lines)
        )
        text = (
            await chat([{"role": "user", "content": prompt}], _system(level))
        ).strip()
        if not text:
            raise RuntimeError("Empty roast from AI")
        await ctx.reply(
            {"text": f"🔥 *Roast for {name}*\n\n{text}", "mentions": [target]}
        )
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("roast", "roasting")
    .in_("fun")
    .desc("Roast someone with AI")
    .prefix_only()
    .cooldown(10)
    .signal("User wants to roast someone for fun", ["roast @user", "roast hard @user"])
    .run(run)
)

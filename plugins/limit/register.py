import re

from src.core.plugin import plugin
from src.limits.limit import build_limit_card, get_limit_info, plans, register_user
from src.storage.db import save_db


async def run(sock, ctx):
    user = ctx.user
    if user.get("registered"):
        info = get_limit_info(user)
        extra_lines = []
        if user.get("username"):
            extra_lines.append(f"👤 Username: *{user['username']}*")
        if user.get("age"):
            extra_lines.append(f"🎂 Age: *{user['age']}*")
        if user.get("province"):
            extra_lines.append(f"📍 Province: *{user['province']}*")
        extra = "\n".join(extra_lines)
        text = "✅ You are already registered!"
        if extra:
            text += f"\n\n{extra}\n"
        text += "\n" + build_limit_card(
            info, user.get("username") or user.get("name") or ctx.pushname
        )
        await ctx.reply(text)
        return
    parts = (ctx.body or "").strip().split()[1:]
    if len(parts) < 3:
        await ctx.reply(
            "\n".join(
                [
                    "📝 *Registration format*",
                    "",
                    "*.register <username> <age> <province>*",
                    "",
                    "Examples:",
                    "*.register levatain 20 West Java*",
                    "*.register johndoe 18 Jakarta*",
                    "",
                    "Requirements:",
                    "• Username min *6 characters*",
                    "• Age must be a valid number (1–120)",
                    "• Province of origin is required",
                    "",
                    f"After registering your limit becomes *{plans()['registered']['max']}%*.",
                ]
            )
        )
        return
    username = parts[0].strip()
    age_raw = parts[1].strip()
    province = " ".join(parts[2:]).strip()
    try:
        age = int(age_raw)
    except ValueError:
        age = -1
    if len(username) < 6:
        await ctx.reply(
            "❌ Username must be at least *6 characters*.\nExample: *.register levatain 20 West Java*"
        )
        return
    if not re.match(r"^[a-zA-Z0-9_]+$", username):
        await ctx.reply(
            "❌ Username may only contain letters, numbers, and underscore (_)."
        )
        return
    if age < 1 or age > 120:
        await ctx.reply(
            "❌ Age must be a valid number (1–120).\nExample: *.register levatain 20 West Java*"
        )
        return
    if not province or len(province) < 2:
        await ctx.reply(
            "❌ Province of origin is required.\nExample: *.register levatain 20 West Java*"
        )
        return
    taken = any(
        other is not user
        and other.get("registered")
        and other.get("username")
        and other["username"].lower() == username.lower()
        for other in (ctx.gdb.get("users") or {}).values()
    )
    if taken:
        await ctx.reply(
            f"❌ Username *{username}* is already taken. Choose another one."
        )
        return
    ok = register_user(user, username=username, age=age, province=province)
    await save_db()
    if not ok:
        info = get_limit_info(user)
        await ctx.reply(
            "✅ You are already registered!\n\n"
            + build_limit_card(
                info, user.get("username") or user.get("name") or ctx.pushname
            )
        )
        return
    info = get_limit_info(user)
    max_limit = plans()["registered"]["max"]
    await ctx.reply(
        "\n".join(
            [
                "🎉 *Registration successful!*",
                "",
                f"👤 Username: *{username}*",
                f"🎂 Age: *{age}*",
                f"📍 Province: *{province}*",
                "",
                f"Limit active: *{max_limit}%*",
                "(100% free + 100% register bonus)",
                "",
                build_limit_card(info, username),
                "",
                "Type *.plan* to see upgrade packages.",
            ]
        )
    )


PLUGIN = (
    plugin("register", "daftar")
    .in_("limit")
    .desc(f"Register account for {plans()['registered']['max']}% limit")
    .prefix_only()
    .signal(
        "User wants to register account for limit bonus",
        [".register username 18 West Java", ".daftar levatain 20 Jakarta"],
    )
    .run(run)
)

from src.core.plugin import plugin
from src.groups.features import FEATURE_MAP
from src.util.utils import get_args
from src.wa.messages import msg


async def run(sock, ctx):
    group = ctx.grp
    if not group:
        await ctx.reply(msg("fail.group_data"))
        return
    args = get_args(ctx.body).strip()
    lower = args.lower()
    command = ctx.command
    if command == "setantilinkmode":
        if not lower:
            await ctx.reply(
                f"🔗 Antilink mode: *{group.get('antilinkMode') or 'kick'}*"
            )
            return
        if lower not in ("kick", "warn", "delete"):
            await ctx.reply("❌ Usage: *.setantilinkmode kick|warn|delete*")
            return
        group["antilinkMode"] = lower
        await ctx.save_db()
        await ctx.reply(f"✅ Antilink mode: *{lower}*")
        return
    if command == "setantilinkwl":
        parts = [part for part in lower.split() if part]
        sub = parts[0] if parts else "list"
        rest = parts[1:]
        whitelist = group.setdefault("antilinkWhitelist", [])
        if sub == "list":
            if whitelist:
                await ctx.reply(
                    "🔗 *Antilink whitelist:*\n"
                    + "\n".join(f"• {domain}" for domain in whitelist)
                )
            else:
                await ctx.reply("ℹ️ Antilink whitelist is empty.")
            return
        domain = " ".join(rest)
        for prefix in ("https://", "http://"):
            if domain.startswith(prefix):
                domain = domain[len(prefix) :]
        domain = domain.removeprefix("www.").split("/")[0]
        if not domain:
            await ctx.reply("❌ Example: *.setantilinkwl add example.com*")
            return
        if sub == "add":
            if domain not in whitelist:
                whitelist.append(domain)
            await ctx.save_db()
            await ctx.reply(f"✅ Added to whitelist: *{domain}*")
            return
        if sub in ("del", "remove"):
            if domain not in whitelist:
                await ctx.reply(f"❌ Not in whitelist: *{domain}*")
                return
            whitelist.remove(domain)
            await ctx.save_db()
            await ctx.reply(f"✅ Removed from whitelist: *{domain}*")
            return
        await ctx.reply("❌ Usage: *.setantilinkwl add|del|list [domain]*")
        return
    if command in ("setall", "enableall", "disableall"):
        off = command == "disableall" or lower in (
            "off",
            "nonaktif",
            "mati",
            "0",
            "disable",
            "false",
        )
        for feature in FEATURE_MAP.values():
            if off:
                group[feature["key"]] = False
            elif feature["key"] not in ("mute", "captcha"):
                group[feature["key"]] = True
        await ctx.save_db()
        if off:
            await ctx.reply("❌ All group features are now *Inactive*.")
            return
        lines = "\n".join(
            f"• {f['label']}" for f in FEATURE_MAP.values() if group.get(f["key"])
        )
        await ctx.reply(
            f"✅ *All group features are now Active:*\n{lines}\n\n"
            "_Mute group and captcha stay unchanged. Use .setmute on or .setcaptcha on if you need them._"
        )
        return
    feature = FEATURE_MAP.get(command)
    if not feature:
        return
    turn_on = lower in ("on", "aktif", "nyala", "1", "enable", "true")
    turn_off = lower in ("off", "nonaktif", "mati", "0", "disable", "false")
    if not turn_on and not turn_off:
        group[feature["key"]] = not bool(group.get(feature["key"]))
    else:
        group[feature["key"]] = turn_on
    await ctx.save_db()
    status = "✅ Active" if group[feature["key"]] else "❌ Inactive"
    await ctx.reply(f"{feature['label']}: *{status}*")


PLUGIN = (
    plugin(
        "setwelcome",
        "setantilink",
        "setantilinkmode",
        "setantilinkwl",
        "setmute",
        "setcaptcha",
        "setautodl",
        "setantispam",
        "setantitagsw",
        "setantitoxic",
        "setantidelete",
        "setanticall",
        "setantiforward",
        "setantimedia",
        "setall",
        "enableall",
        "disableall",
    )
    .in_("group")
    .desc(
        "Group feature settings (welcome, antilink, antispam, antitoxic, antidelete, anticall, autodl, etc.)"
    )
    .show_all_aliases()
    .admin_only()
    .group_only()
    .signal(
        "User asks to enable/disable a group feature like welcome, antilink, antispam, antitoxic, antidelete, anticall, antiforward, antimedia, captcha, autodl, or set antilink mode/whitelist",
        [
            "enable welcome",
            "enable all group features",
            "disable all group features",
            "disable antilink",
            "enable captcha",
            "setantilinkmode warn",
            "setantilinkwl add example.com",
        ],
    )
    .run(run)
)

from src.core.loader import reload_plugins
from src.core.plugin import plugin
from src.wa.jid import jid_number, jid_to_string
from src.wa.messages import msg


async def run(sock, ctx):
    if ctx.command == "reload":
        result = reload_plugins(ctx.settings.plugins_dir)
        await ctx.reply(
            msg(
                "done.reload",
                {"ok": result.get("ok", 0), "fail": result.get("fail", 0)},
            )
        )
        return
    if ctx.command == "maintenance":
        settings = ctx.gdb.setdefault("settings", {})
        settings["maintenance"] = not settings.get("maintenance")
        await ctx.save_db()
        status = "🔧 ON" if settings.get("maintenance") else "✅ OFF"
        await ctx.reply(msg("done.maintenance", {"status": status}))
        return
    raw_target = ctx.mentioned_jid[0] if ctx.mentioned_jid else None
    if not raw_target:
        await ctx.reply(msg("need.tag_ban"))
        return
    if isinstance(raw_target, str):
        clean = raw_target.split(":")[0]
        num = clean.split("@")[0]
        target_id = f"{num}@lid" if "@lid" in clean else f"{num}@s.whatsapp.net"
    else:
        target_id = jid_to_string(raw_target)
    num = target_id.split("@")[0]
    alt_form = f"{num}@s.whatsapp.net" if "@lid" in target_id else f"{num}@lid"
    users = ctx.db.get("users", {})
    found_id = (
        target_id if target_id in users else (alt_form if alt_form in users else None)
    )
    if not found_id:
        await ctx.reply(msg("fail.user_not_found"))
        return
    users[found_id]["banned"] = ctx.command == "ban"
    await ctx.save_db()
    text = (
        msg("done.ban", {"num": num})
        if ctx.command == "ban"
        else msg("done.unban", {"num": num})
    )
    await ctx.reply(text, {"mentions": [target_id]})


PLUGIN = (
    plugin("reload", "maintenance", "ban", "unban")
    .in_("owner")
    .desc("System commands for owner")
    .show_all_aliases()
    .owner_only()
    .run(run)
)

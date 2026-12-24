from src.core.loader import plugins
from src.core.maintenance import state
from src.core.plugin import plugin
from src.wa.messages import msg

USAGE = (
    "*.mt* — whole-bot maintenance (on/off)\n*.mt on play* — disable one command\n*.mt on category download* — disable a category\n*.mt off play* — enable it again\n*.mt off all* — enable everything\n*.mt list* — show what is under maintenance"
)


def _interface(item) -> dict:
    return item.meta.get("interface") or item.meta


async def run(sock, ctx):
    args = ctx.raw_args.lower().split()
    data = state(ctx.gdb)
    if not args:  # tanpa argumen: maintenance seluruh bot, seperti sebelumnya
        settings = ctx.gdb["settings"]
        settings["maintenance"] = not settings.get("maintenance")
        await ctx.save_db()
        status = "🔧 ON" if settings.get("maintenance") else "✅ OFF"
        await ctx.reply(msg("done.maintenance", {"status": status}))
        return
    if args == ["list"]:
        await ctx.reply(
            f"🛠️ *Maintenance*\nCommands: {', '.join(data['commands']) or '-'}\n"
            f"Categories: {', '.join(data['tags']) or '-'}"
        )
        return
    if args == ["off", "all"]:
        data["commands"].clear()
        data["tags"].clear()
        await ctx.save_db()
        await ctx.reply("✅ Everything is active again.")
        return
    if len(args) < 2 or args[0] not in ("on", "off"):
        await ctx.reply(USAGE)
        return
    is_tag = args[1] in ("kategori", "category") and len(args) > 2
    name = args[2] if is_tag else args[1].lstrip(".")
    if is_tag:
        key, known = "tags", name in {_interface(p).get("tag") for p in plugins.values()}
    else:
        key, known = "commands", name in plugins
        if known:
            name = _interface(plugins[name])["cmd"][0]  # alias ikut terblokir
    if args[0] == "on":
        if not known:
            await ctx.reply(f"❌ *{name}* not found.")
            return
        if name not in data[key]:
            data[key].append(name)
        text = f"🛠️ *{name}* is now under maintenance."
    else:
        if name not in data[key]:
            await ctx.reply(f"❌ *{name}* is not under maintenance.")
            return
        data[key].remove(name)
        text = f"✅ *{name}* is active again."
    await ctx.save_db()
    await ctx.reply(text)


PLUGIN = (
    plugin("maintenance", "mt")
    .in_("owner")
    .desc("Maintenance mode per command or category")
    .prefix_only()
    .owner_only()
    .run(run)
)

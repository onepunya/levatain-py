from src.core.loader import plugins
from src.core.plugin import plugin
from src.wa.messages import msg


async def run(sock, ctx):
    quoted = (ctx.quoted or {}).get("raw", {}).get("message") if ctx.quoted else None
    sticker = getattr(quoted, "stickerMessage", None) if quoted is not None else None
    if sticker is None or not sticker.ListFields():
        await ctx.reply(msg("need.sticker_reply"))
        return
    arg = " ".join(ctx.raw_args.strip().split()).lower()
    if not arg:
        await ctx.reply(msg("need.command"))
        return
    raw_hash = (
        getattr(sticker, "fileSHA256", None)
        or getattr(sticker, "fileSha256", None)
        or b""
    )
    digest = bytes(raw_hash).hex()
    settings = ctx.gdb.setdefault("settings", {})
    mapping = settings.setdefault("stickerCmds", {})
    if arg in ("hapus", "del", "remove"):
        mapping.pop(digest, None)
        await ctx.save_db()
        await ctx.reply(msg("done.sticker_unset"))
        return
    if arg not in plugins:
        await ctx.reply(msg("fail.cmd_missing", {"arg": arg}))
        return
    mapping[digest] = arg
    await ctx.save_db()
    await ctx.reply(msg("done.sticker_set", {"cmd": arg}))


PLUGIN = (
    plugin("setsticker", "stikercmd")
    .in_("owner")
    .desc(
        'Register a sticker as a command trigger. Reply to a sticker + command name, or "remove" to unregister.'
    )
    .prefix_only()
    .owner_only()
    .signal(
        "register a sticker as a bot command",
        [".setsticker nightcore (reply sticker)", ".setsticker remove (reply sticker)"],
    )
    .run(run)
)

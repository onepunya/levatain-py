from src.core.plugin import plugin
from src.wa.messages import msg

LANGS = ("en", "id")


async def run(sock, ctx):
    arg = " ".join(ctx.body.split()[1:]).strip().lower()
    current = "id" if ctx.user.get("lang") == "id" else "en"
    if not arg:
        await ctx.reply(
            msg("lang.current", {"lang": current}) + "\n\n" + msg("lang.usage")
        )
        return
    if arg not in LANGS:
        await ctx.reply(msg("lang.invalid"))
        return
    ctx.user["lang"] = arg
    await ctx.save_db()
    await ctx.reply(msg("lang.set", {"lang": arg}))


PLUGIN = (
    plugin("lang", "language")
    .in_("main")
    .desc("Set AI reply language for your account")
    .prefix_only()
    .cooldown(2)
    .signal(
        "User wants to change AI language or set language preference",
        ["set language english", "change language to indonesian", "lang en", "lang id"],
    )
    .run(run)
)

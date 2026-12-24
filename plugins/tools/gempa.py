from src.core.plugin import plugin
from src.media.mediaLimit import send_remote_media
from src.runtime.scheduler import fetch_gempa, format_gempa, shakemap_url
from src.wa.messages import msg


async def run(sock, ctx):
    if ctx.command in ("gempa", "cekgempa"):
        try:
            g = await fetch_gempa()
            caption = format_gempa(g)
            url = shakemap_url(g)
            if url:
                try:
                    await send_remote_media(
                        sock, ctx.chat, url, "image", caption, quoted=ctx.raw
                    )
                    return
                except Exception:
                    pass
            await ctx.reply(caption)
        except Exception as exc:
            await ctx.reply(msg("fail.bmkg", {"msg": exc}))
        return
    if ctx.is_group and not ctx.is_admin and not ctx.is_owner:
        await ctx.reply(msg("sys.admin_only_short"))
        return
    settings = ctx.gdb.setdefault("settings", {})
    subs = settings.setdefault("gempaSubscribers", [])
    if ctx.command == "gempaon":
        if ctx.chat not in subs:
            subs.append(ctx.chat)
        await ctx.save_db()
        await ctx.reply(msg("done.gempa_on"))
        return
    if ctx.chat in subs:
        subs.remove(ctx.chat)
    await ctx.save_db()
    await ctx.reply(msg("done.gempa_off"))


PLUGIN = (
    plugin("gempa", "cekgempa", "gempaon", "gempaoff")
    .in_("tools")
    .desc("Check latest earthquake info (BMKG) & set auto alerts in this chat")
    .show_all_aliases()
    .signal(
        'User asks for latest earthquake info with command="gempa", or to enable notifications',
        [
            "any earthquakes?",
            "check latest earthquake",
            "earthquake info today",
            "enable earthquake alerts here",
            "disable earthquake notifications",
            "subscribe to automatic earthquake info",
        ],
    )
    .run(run)
)

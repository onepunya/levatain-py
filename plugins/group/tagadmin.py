from src.core.plugin import plugin
from src.util.utils import get_args
from src.wa.jid import jid_number
from src.wa.messages import msg


async def run(sock, ctx):
    if not ctx.admins:
        await ctx.reply(msg("fail.no_admins"))
        return
    text = get_args(ctx.body) or "📢 Calling all admins!"
    listing = "\n".join(
        f"{index}. @{jid_number(admin)}"
        for index, admin in enumerate(ctx.admins, start=1)
    )
    await ctx.reply({"text": f"{text}\n\n{listing}", "mentions": ctx.admins})


PLUGIN = (
    plugin("tagadmin")
    .in_("group")
    .desc("Tag all admins group")
    .prefix_only()
    .group_only()
    .cooldown(10)
    .signal(
        "User asks to tag/call all group admins",
        ["tagadmin please check", "call all admins"],
    )
    .run(run)
)

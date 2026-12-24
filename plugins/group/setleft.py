from src.core.plugin import plugin
from src.util.utils import get_args
from src.wa.messages import msg


async def run(sock, ctx):
    text = get_args(ctx.body)
    group = ctx.grp
    if not text:
        await ctx.reply(msg("need.text"))
        return
    if text.lower() == "off":
        group["leftText"] = ""
        await ctx.save_db()
        await ctx.reply(msg("done.left_reset"))
        return
    group["leftText"] = text
    await ctx.save_db()
    await ctx.reply(f"✅ Leave message set:\n\n{text}")


PLUGIN = (
    plugin("setleft")
    .in_("group")
    .desc("Set custom leave message when a member leaves (@user & @group)")
    .prefix_only()
    .admin_only()
    .group_only()
    .signal(
        "User asks to set leave/goodbye message when a member leaves the group",
        ["setleft goodbye @user from @group", "setleft off"],
    )
    .run(run)
)

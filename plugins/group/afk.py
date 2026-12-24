import time

from src.core.plugin import plugin
from src.util.utils import get_args
from src.wa.jid import jid_number
from src.wa.messages import msg


async def run(sock, ctx):
    if not ctx.is_group:
        await ctx.reply(msg("sys.group_only_short"))
        return
    reason = get_args(ctx.body) or ""
    ctx.grp.setdefault("afk", {})[str(ctx.primary_id)] = {
        "since": int(time.time() * 1000),
        "reason": reason,
    }
    await ctx.save_db()
    tag = jid_number(ctx.primary_id)
    await ctx.reply(
        {
            "text": f"┌───「 *AFK STATUS ON* 」\n├ *User:* @{tag}\n├ *Reason:* {reason or 'None'}\n└ _The bot will notify if someone mentions you._",
            "mentions": [ctx.primary_id],
        }
    )


PLUGIN = (
    plugin("afk")
    .in_("group")
    .desc("Set AFK status; bot notifies when you are tagged/replied")
    .prefix_only()
    .signal(
        "User wants to set AFK status or is unavailable",
        ["afk lagi makan", "afk", "afk sholat dulu"],
    )
    .run(run)
)

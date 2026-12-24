from src.core.plugin import plugin
from src.limits.limit import build_limit_card, get_limit_info
from src.storage.db import save_db


async def run(sock, ctx):
    info = get_limit_info(ctx.user)
    await save_db()
    await ctx.reply(
        build_limit_card(info, ctx.user.get("name") or ctx.pushname or "User")
    )


PLUGIN = (
    plugin("limit", "ceklimit")
    .in_("limit")
    .desc("Check remaining usage limit with animated bar")
    .prefix_only()
    .signal("User wants to check limit quota remaining", [".limit", ".ceklimit"])
    .run(run)
)

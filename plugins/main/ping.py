import time

from src.core.plugin import plugin
from src.wa.messages import msg


async def run(sock, ctx):
    start = time.time() * 1000
    await ctx.reply(msg("ping.pong"))
    latency = int(time.time() * 1000 - start)
    await ctx.reply(msg("ping.latency", {"ms": latency}))


PLUGIN = (
    plugin("ping")
    .in_("main")
    .desc("Check bot status and latency")
    .prefix_only()
    .signal(
        "User asks to check bot status, ping, or latency", ["ping", "is the bot alive?"]
    )
    .run(run)
)

from src.core.plugin import plugin
from src.tools.plugin_check import check_plugins


async def run(sock, ctx):
    words = ctx.raw_args.lower().split()
    only = next((w for w in words if w != "api"), "")
    report, _ = await check_plugins(only, "api" in words)
    await ctx.reply(report[:3800])


PLUGIN = (
    plugin("cekplugin", "checkplugin")
    .in_("owner")
    .desc("Check that every plugin loads (add 'api' to probe API hosts)")
    .prefix_only()
    .owner_only()
    .cooldown(30)
    .run(run)
)

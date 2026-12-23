from src.core.plugin import plugin
from src.wa.progress import ProgressMessage
from src.storage.github_sync import is_enabled, push_source
from src.wa.messages import msg


async def run(sock, ctx):
    if not is_enabled():
        await ctx.reply(msg("fail.github_not_configured"))
        return
    message = (ctx.raw_args or "").strip() or "chore: sync source from levatain-py"
    await ctx.typing()
    bar = ProgressMessage(sock, ctx.chat, quoted=ctx.raw)
    await bar.start(msg("wait.github_push"))
    try:
        count, url = await push_source(message)
        await bar.done(msg("done.github_push", {"count": count, "url": url}))
    except Exception as exc:
        await bar.fail(msg("fail.github_push", {"msg": str(exc)}))


PLUGIN = (
    plugin("pushgh", "deploy")
    .in_("owner")
    .desc("Push bot source to GitHub")
    .show_all_aliases()
    .owner_only()
    .signal("Owner wants to push source code to GitHub", ["pushgh", "sync github"])
    .run(run)
)

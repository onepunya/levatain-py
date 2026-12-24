from src.core.plugin import plugin
from src.rpg import claim_daily, format_aether, format_wait, t
from src.rpg.guard import require_char


async def run(sock, ctx):
    ready = await require_char(ctx)
    if not ready:
        return
    _user, char, lang = ready
    result = claim_daily(char)
    if not result.get("ok"):
        await ctx.reply(t("daily_already", lang, format_wait(result["waitMs"])))
        return
    await ctx.save_db()
    await ctx.reply(
        t(
            "daily_claimed",
            lang,
            format_aether(result["amount"]),
            format_aether(result["total"]),
        )
    )


PLUGIN = (
    plugin("daily", "klaim", "hadiah")
    .in_("rpg")
    .desc("Claim daily Aether reward")
    .prefix_only()
    .cooldown(3)
    .signal("User wants to claim daily reward or daily Aether", [".daily", ".klaim"])
    .run(run)
)

from src.core.plugin import plugin
from src.rpg import ensure_bank, format_aether, t
from src.rpg.guard import require_char


async def run(sock, ctx):
    ready = await require_char(ctx)
    if not ready:
        return
    _user, char, lang = ready
    ensure_bank(char)
    await ctx.reply(
        t(
            "bank_status",
            lang,
            format_aether(char.get("aether")),
            format_aether(char.get("bank") or 0),
        )
    )


PLUGIN = (
    plugin("balance", "bal", "aether", "saldo")
    .in_("rpg")
    .desc("Check Aether balance")
    .prefix_only()
    .signal(
        "User wants to check Aether balance or money", [".balance", ".bal", ".aether"]
    )
    .run(run)
)

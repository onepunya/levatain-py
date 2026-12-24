from src.core.plugin import plugin
from src.rpg import build_shop_text, format_aether, t
from src.rpg.guard import require_char


async def run(sock, ctx):
    ready = await require_char(ctx)
    if not ready:
        return
    _user, char, lang = ready
    wallet_line = (
        f"Your Aether: *{format_aether(char.get('aether'))}*"
        if lang == "en"
        else f"Aether kamu: *{format_aether(char.get('aether'))}*"
    )
    await ctx.reply(
        "\n".join(
            [
                t("shop_title", lang),
                "━━━━━━━━━━━━━━━━",
                wallet_line,
                "",
                build_shop_text(lang),
                "━━━━━━━━━━━━━━━━",
                t("shop_footer", lang),
            ]
        )
    )


PLUGIN = (
    plugin("shop", "toko", "store")
    .in_("rpg")
    .desc("Open Aether shop catalog")
    .prefix_only()
    .signal("User wants to open shop or store", [".shop", ".toko"])
    .run(run)
)

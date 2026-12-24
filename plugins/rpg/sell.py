from src.core.plugin import plugin
from src.rpg import format_aether, sell_item, t
from src.rpg.guard import require_char


async def run(sock, ctx):
    ready = await require_char(ctx)
    if not ready:
        return
    _user, char, lang = ready
    parts = (ctx.body or "").strip().split()[1:]
    item_id = (parts[0] if parts else "").lower()
    try:
        qty = int(parts[1]) if len(parts) > 1 else 1
    except ValueError:
        qty = 1
    if not item_id:
        await ctx.reply(t("sell_need", lang))
        return
    result = sell_item(char, item_id, qty)
    if not result.get("ok"):
        await ctx.reply(t("item_not_found", lang))
        return
    await ctx.save_db()
    name = result["item"]["name"].get(lang) or result["item"]["name"]["en"]
    await ctx.reply(
        t(
            "sell_ok",
            lang,
            name,
            result["qty"],
            format_aether(result["gain"]),
            format_aether(result["balance"]),
        )
    )


PLUGIN = (
    plugin("sell", "jual")
    .in_("rpg")
    .desc("Sell item from inventory")
    .prefix_only()
    .cooldown(2)
    .signal("User wants to sell item", [".sell wooden_sword", ".jual copper_ring 2"])
    .run(run)
)

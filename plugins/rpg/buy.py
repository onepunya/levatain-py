from src.core.plugin import plugin
from src.rpg import buy_item, format_aether, t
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
        await ctx.reply(t("buy_need", lang))
        return
    result = buy_item(char, item_id, qty)
    if not result.get("ok"):
        messages = {
            "INVALID": t("item_not_found", lang),
            "NOT_FOR_SALE": t("not_for_sale", lang),
            "NO_MONEY": t(
                "no_money",
                lang,
                format_aether(result.get("need")),
                format_aether(result.get("have")),
            ),
            "FULL": t("inv_full", lang),
        }
        await ctx.reply(
            messages.get(result.get("reason"), f"❌ {result.get('reason')}")
        )
        return
    await ctx.save_db()
    name = result["item"]["name"].get(lang) or result["item"]["name"]["en"]
    await ctx.reply(
        t(
            "buy_ok",
            lang,
            name,
            result["qty"],
            format_aether(result["price"]),
            format_aether(result["balance"]),
        )
    )


PLUGIN = (
    plugin("buy", "beli")
    .in_("rpg")
    .desc("Buy item from shop")
    .prefix_only()
    .cooldown(2)
    .signal(
        "User wants to buy item from shop", [".buy wooden_sword", ".beli iron_sword 2"]
    )
    .run(run)
)

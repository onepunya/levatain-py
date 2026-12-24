from src.core.plugin import plugin
from src.rpg import equip_item, t
from src.rpg.guard import require_char


async def run(sock, ctx):
    ready = await require_char(ctx)
    if not ready:
        return
    _user, char, lang = ready
    parts = (ctx.body or "").strip().split()[1:]
    item_id = (parts[0] if parts else "").lower()
    if not item_id:
        await ctx.reply(t("equip_need_id", lang))
        return
    result = equip_item(char, item_id)
    if not result.get("ok"):
        messages = {
            "NOT_FOUND": t("item_not_found", lang),
            "NOT_EQUIPMENT": t("not_equipment", lang),
            "LEVEL": t("level_too_low", lang, result.get("req")),
            "FULL": t("inv_full", lang),
        }
        await ctx.reply(
            messages.get(result.get("reason"), f"❌ {result.get('reason')}")
        )
        return
    await ctx.save_db()
    name = result["item"]["name"].get(lang) or result["item"]["name"]["en"]
    await ctx.reply(t("equip_ok", lang, name, result["slot"]))


PLUGIN = (
    plugin("equip", "pakai", "wear")
    .in_("rpg")
    .desc("Equip an item from inventory")
    .prefix_only()
    .cooldown(2)
    .signal("User wants to equip an item", [".equip wooden_sword", ".pakai iron_sword"])
    .run(run)
)

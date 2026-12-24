from src.core.plugin import plugin
from src.rpg import get_item, t, unequip_slot
from src.rpg.guard import require_char


async def run(sock, ctx):
    ready = await require_char(ctx)
    if not ready:
        return
    _user, char, lang = ready
    parts = (ctx.body or "").strip().split()[1:]
    slot = (parts[0] if parts else "").lower()
    if not slot:
        await ctx.reply(t("unequip_need_slot", lang))
        return
    result = unequip_slot(char, slot)
    if not result.get("ok"):
        messages = {
            "EMPTY": t("slot_empty", lang),
            "FULL": t("inv_full", lang),
            "BAD_SLOT": t("unequip_need_slot", lang),
        }
        await ctx.reply(
            messages.get(result.get("reason"), f"❌ {result.get('reason')}")
        )
        return
    await ctx.save_db()
    item = get_item(result["itemId"])
    name = (item["name"].get(lang) or item["name"]["en"]) if item else result["itemId"]
    await ctx.reply(t("unequip_ok", lang, name, result["slot"]))


PLUGIN = (
    plugin("unequip", "unwear", "lepas")
    .in_("rpg")
    .desc("Unequip an item by slot")
    .prefix_only()
    .cooldown(2)
    .signal("User wants to unequip an item", [".unequip weapon", ".lepas armor"])
    .run(run)
)

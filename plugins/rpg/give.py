import re

from src.core.plugin import plugin
from src.rpg import display_name, find_user_in_db, get_character, t, transfer_item
from src.rpg.guard import require_char
from src.rpg.trade import resolve_target_id


async def run(sock, ctx):
    ready = await require_char(ctx)
    if not ready:
        return
    _user, char, lang = ready
    target_id = resolve_target_id(ctx)
    if not target_id:
        await ctx.reply(t("give_need", lang))
        return
    found = find_user_in_db(ctx.gdb, target_id)
    if not found:
        await ctx.reply(t("no_target", lang))
        return
    if found["id"] == ctx.primary_id:
        await ctx.reply(t("self_trade", lang))
        return
    target_char = get_character(found["user"])
    if not target_char:
        await ctx.reply(t("target_no_rpg", lang))
        return
    parts = (ctx.body or "").strip().split()[1:]
    item_id = None
    qty = 1
    for part in parts:
        if part.startswith("@"):
            continue
        if part.isdigit() and item_id:
            qty = int(part) or 1
            continue
        cleaned = re.sub(r"[^a-z0-9_]", "", part.lower())
        if cleaned and re.search(r"[a-z]", cleaned):
            item_id = cleaned
    if not item_id:
        await ctx.reply(t("give_need", lang))
        return
    result = transfer_item(char, target_char, item_id, qty)
    if not result.get("ok"):
        messages = {
            "NOT_FOUND": t("item_not_found", lang),
            "INVALID": t("item_not_found", lang),
            "TARGET_FULL": t("target_full", lang),
        }
        await ctx.reply(
            messages.get(result.get("reason"), f"❌ {result.get('reason')}")
        )
        return
    await ctx.save_db()
    item_name = result["item"]["name"].get(lang) or result["item"]["name"]["en"]
    await ctx.reply(
        t(
            "give_ok",
            lang,
            item_name,
            result["qty"],
            display_name(ctx.gdb, found["id"], "Player"),
        )
    )


PLUGIN = (
    plugin("give", "kasih", "beri")
    .in_("rpg")
    .desc("Give item to another player")
    .prefix_only()
    .cooldown(3)
    .signal(
        "User wants to give item to another player",
        [".give @user wooden_sword", ".kasih iron_sword"],
    )
    .run(run)
)

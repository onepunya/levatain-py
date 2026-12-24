import re

from src.core.plugin import plugin
from src.rpg import (
    display_name,
    find_user_in_db,
    format_aether,
    get_character,
    t,
    transfer_aether,
)
from src.rpg.guard import require_char
from src.rpg.trade import resolve_target_id


async def run(sock, ctx):
    ready = await require_char(ctx)
    if not ready:
        return
    _user, char, lang = ready
    target_id = resolve_target_id(ctx)
    if not target_id:
        await ctx.reply(t("pay_need", lang))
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
    target_digits = re.sub(r"\D", "", target_id)
    amount = None
    for part in parts:
        if part.startswith("@"):
            continue
        digits = re.sub(r"\D", "", part)
        if digits and digits == target_digits:
            continue
        if digits and int(digits) > 0:
            amount = int(digits)
            break
    if not amount:
        await ctx.reply(t("pay_need", lang))
        return
    result = transfer_aether(char, target_char, amount)
    if not result.get("ok"):
        if result.get("reason") == "NO_MONEY":
            await ctx.reply(
                t(
                    "no_money",
                    lang,
                    format_aether(amount),
                    format_aether(result.get("have")),
                )
            )
        else:
            await ctx.reply(t("bad_amount", lang))
        return
    await ctx.save_db()
    await ctx.reply(
        t(
            "pay_ok",
            lang,
            format_aether(result["amount"]),
            display_name(ctx.gdb, found["id"], "Player"),
        )
    )


PLUGIN = (
    plugin("pay", "transfer", "kirim")
    .in_("rpg")
    .desc("Transfer Aether to another player")
    .prefix_only()
    .cooldown(3)
    .signal("User wants to pay or transfer Aether", [".pay @user 100", ".transfer 50"])
    .run(run)
)

from src.core.plugin import plugin
from src.rpg import (
    GAMBLE_MAX,
    GAMBLE_MIN,
    can_gamble,
    coin_flip,
    ensure_bank,
    format_aether,
    mark_gamble,
    parse_bet,
    t,
)
from src.rpg.gamble import format_wait_short as format_gamble_wait
from src.rpg.guard import require_char


async def run(sock, ctx):
    ready = await require_char(ctx)
    if not ready:
        return
    _user, char, lang = ready
    ensure_bank(char)
    parts = (ctx.body or "").strip().split()[1:]
    mode = (parts[0] if parts else "").lower()
    if not mode or mode == "help":
        await ctx.reply(t("gamble_help", lang))
        return
    if mode in ("coin", "koin", "flip"):
        cooldown = can_gamble(ctx.primary_id)
        if not cooldown.get("ok"):
            await ctx.reply(
                t("gamble_cd", lang, format_gamble_wait(cooldown["waitMs"]))
            )
            return
        bet_raw = parts[1] if len(parts) > 1 else ""
        pick = parts[2] if len(parts) > 2 else ""
        bet = parse_bet(bet_raw, char.get("aether"))
        if not bet.get("ok"):
            reason = bet.get("reason")
            if reason == "MIN":
                await ctx.reply(t("bank_min", lang, format_aether(GAMBLE_MIN)))
            elif reason == "MAX":
                await ctx.reply(t("gamble_max", lang, format_aether(GAMBLE_MAX)))
            elif reason == "NO_MONEY":
                await ctx.reply(
                    t(
                        "no_money",
                        lang,
                        format_aether(bet_raw),
                        format_aether(bet.get("have")),
                    )
                )
            else:
                await ctx.reply(t("gamble_bad_pick", lang))
            return
        if not pick:
            await ctx.reply(t("gamble_bad_pick", lang) + "\n" + t("gamble_help", lang))
            return
        result = coin_flip(char, bet["amount"], pick)
        if not result.get("ok"):
            await ctx.reply(t("gamble_bad_pick", lang))
            return
        mark_gamble(ctx.primary_id)
        await ctx.save_db()
        pick_label = (
            ("Head" if lang == "en" else "Angka")
            if result["pick"] == "heads"
            else ("Tail" if lang == "en" else "Gambar")
        )
        result_label = (
            ("Head" if lang == "en" else "Angka")
            if result["result"] == "heads"
            else ("Tail" if lang == "en" else "Gambar")
        )
        if result["win"]:
            await ctx.reply(
                t(
                    "gamble_win",
                    lang,
                    pick_label,
                    result_label,
                    format_aether(result["payout"]),
                    format_aether(result["wallet"]),
                )
            )
        else:
            await ctx.reply(
                t(
                    "gamble_lose",
                    lang,
                    pick_label,
                    result_label,
                    format_aether(result["amount"]),
                    format_aether(result["wallet"]),
                )
            )
        return
    await ctx.reply(t("gamble_help", lang))


PLUGIN = (
    plugin("judi", "bet", "gamble", "coin")
    .in_("rpg")
    .desc("Gamble Aether — coinflip")
    .prefix_only()
    .cooldown(2)
    .signal(
        "User wants to gamble or coinflip bet Aether",
        [".judi coin 100 head", ".judi coin 50 gambar", ".bet coin 100 tail"],
    )
    .run(run)
)

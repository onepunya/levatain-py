from src.core.plugin import plugin
from src.rpg import (
    BANK_MAX,
    BANK_MIN,
    deposit,
    deposit_all,
    ensure_bank,
    format_aether,
    t,
    withdraw,
    withdraw_all,
)
from src.rpg.guard import require_char


async def run(sock, ctx):
    ready = await require_char(ctx)
    if not ready:
        return
    _user, char, lang = ready
    ensure_bank(char)
    parts = (ctx.body or "").strip().split()[1:]
    action = (parts[0] if parts else "").lower()
    amount_raw = (parts[1] if len(parts) > 1 else "").lower()
    if not action or action in ("status", "info"):
        await ctx.reply(
            "\n".join(
                [
                    t("bank_title", lang),
                    "━━━━━━━━━━━━━━━━",
                    t(
                        "bank_status",
                        lang,
                        format_aether(char.get("aether")),
                        format_aether(char.get("bank") or 0),
                    ),
                    "━━━━━━━━━━━━━━━━",
                    t("bank_help", lang),
                ]
            )
        )
        return
    if action in ("deposit", "dep", "tabung", "simpan"):
        result = (
            deposit_all(char)
            if amount_raw in ("all", "semua")
            else deposit(char, amount_raw)
        )
        if not result.get("ok"):
            reason = result.get("reason")
            if reason == "MIN":
                await ctx.reply(t("bank_min", lang, format_aether(BANK_MIN)))
            elif reason == "NO_MONEY":
                await ctx.reply(
                    t(
                        "no_money",
                        lang,
                        format_aether(amount_raw),
                        format_aether(result.get("have")),
                    )
                )
            elif reason == "BANK_FULL":
                await ctx.reply(t("bank_full", lang, format_aether(BANK_MAX)))
            else:
                await ctx.reply(f"❌ {reason}")
            return
        await ctx.save_db()
        await ctx.reply(
            t(
                "bank_deposit_ok",
                lang,
                format_aether(result["amount"]),
                format_aether(result["wallet"]),
                format_aether(result["bank"]),
            )
        )
        return
    if action in ("withdraw", "wd", "tarik", "ambil"):
        result = (
            withdraw_all(char)
            if amount_raw in ("all", "semua")
            else withdraw(char, amount_raw)
        )
        if not result.get("ok"):
            if result.get("reason") == "MIN":
                await ctx.reply(t("bank_min", lang, format_aether(BANK_MIN)))
            elif result.get("reason") == "NO_BANK":
                await ctx.reply(t("bank_no", lang, format_aether(result.get("have"))))
            else:
                await ctx.reply(f"❌ {result.get('reason')}")
            return
        await ctx.save_db()
        await ctx.reply(
            t(
                "bank_withdraw_ok",
                lang,
                format_aether(result["amount"]),
                format_aether(result["wallet"]),
                format_aether(result["bank"]),
            )
        )
        return
    await ctx.reply(t("bank_help", lang))


PLUGIN = (
    plugin("bank", "bankaether", "tabungan")
    .in_("rpg")
    .desc("Bank — deposit and withdraw Aether")
    .prefix_only()
    .cooldown(2)
    .signal(
        "User wants bank deposit withdraw savings",
        [".bank", ".bank deposit 100", ".bank withdraw 50", ".bank deposit all"],
    )
    .run(run)
)

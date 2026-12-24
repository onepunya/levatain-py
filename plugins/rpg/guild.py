from src.core.plugin import plugin
from src.rpg import (
    GUILD_CREATE_COST,
    build_guild_list_text,
    build_guild_text,
    create_guild,
    format_aether,
    get_guild,
    join_guild,
    leave_guild,
    t,
)
from src.rpg.guard import require_char


async def run(sock, ctx):
    ready = await require_char(ctx)
    if not ready:
        return
    _user, char, lang = ready
    parts = (ctx.body or "").strip().split()[1:]
    action = (parts[0] if parts else "").lower()
    name_arg = " ".join(parts[1:]).strip()
    if not action or action == "info":
        await ctx.reply(build_guild_text(ctx.gdb, get_guild(ctx.gdb, char), lang))
        return
    if action in ("list", "daftar"):
        await ctx.reply(build_guild_list_text(ctx.gdb, lang))
        return
    if action in ("create", "buat"):
        if not name_arg:
            await ctx.reply(t("guild_need_name", lang))
            return
        result = create_guild(ctx.gdb, ctx.primary_id, char, name_arg)
        if not result.get("ok"):
            messages = {
                "IN_GUILD": t("guild_in", lang),
                "BAD_NAME": t("guild_bad_name", lang),
                "NAME_TAKEN": t("guild_taken", lang),
                "NO_MONEY": t(
                    "no_money",
                    lang,
                    format_aether(result.get("need") or GUILD_CREATE_COST),
                    format_aether(char.get("aether")),
                ),
            }
            await ctx.reply(
                messages.get(result.get("reason"), f"❌ {result.get('reason')}")
            )
            return
        await ctx.save_db()
        await ctx.reply(
            t(
                "guild_created",
                lang,
                result["guild"]["name"],
                format_aether(GUILD_CREATE_COST),
            )
        )
        return
    if action in ("join", "gabung"):
        if not name_arg:
            await ctx.reply(t("guild_need_name", lang))
            return
        result = join_guild(ctx.gdb, ctx.primary_id, char, name_arg)
        if not result.get("ok"):
            messages = {
                "IN_GUILD": t("guild_in", lang),
                "NOT_FOUND": t("guild_not_found", lang),
                "FULL": t("guild_full", lang),
            }
            await ctx.reply(
                messages.get(result.get("reason"), f"❌ {result.get('reason')}")
            )
            return
        await ctx.save_db()
        await ctx.reply(t("guild_joined", lang, result["guild"]["name"]))
        return
    if action in ("leave", "keluar"):
        result = leave_guild(ctx.gdb, ctx.primary_id, char)
        if not result.get("ok"):
            await ctx.reply(t("guild_no", lang))
            return
        await ctx.save_db()
        await ctx.reply(t("guild_left", lang))
        return
    await ctx.reply(t("guild_need_name", lang))


PLUGIN = (
    plugin("guild", "serikat")
    .in_("rpg")
    .desc("Guild system — create, join, leave, info")
    .prefix_only()
    .cooldown(2)
    .signal(
        "User wants guild create join leave info",
        [".guild", ".guild create Dragon", ".guild join Dragon", ".guild leave"],
    )
    .run(run)
)

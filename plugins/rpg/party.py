from src.core.plugin import plugin
from src.rpg import (
    accept_invite,
    build_party_text,
    create_party,
    display_name,
    find_user_in_db,
    get_character,
    get_party,
    invite_to_party,
    leave_party,
    t,
)
from src.rpg.guard import require_char
from src.rpg.trade import resolve_target_id


async def run(sock, ctx):
    ready = await require_char(ctx)
    if not ready:
        return
    _user, char, lang = ready
    parts = (ctx.body or "").strip().split()[1:]
    action = (parts[0] if parts else "").lower()
    if not action or action == "info":
        await ctx.reply(
            build_party_text(ctx.gdb, get_party(ctx.gdb, char), lang)
            + "\n\n*.party create / invite / accept / leave*"
        )
        return
    if action in ("create", "buat"):
        result = create_party(ctx.gdb, ctx.primary_id, char)
        if not result.get("ok"):
            await ctx.reply(t("party_in", lang))
            return
        await ctx.save_db()
        await ctx.reply(t("party_created", lang))
        return
    if action in ("invite", "undang"):
        party = get_party(ctx.gdb, char)
        if not party:
            await ctx.reply(t("party_no", lang))
            return
        target_id = resolve_target_id(ctx)
        if not target_id:
            await ctx.reply(
                "❌ Tag or reply to invite."
                if lang == "en"
                else "❌ Tag or reply to someone to invite them."
            )
            return
        found = find_user_in_db(ctx.gdb, target_id)
        if not found:
            await ctx.reply(t("no_target", lang))
            return
        if not get_character(found["user"]):
            await ctx.reply(t("target_no_rpg", lang))
            return
        result = invite_to_party(ctx.gdb, party, ctx.primary_id, found["id"])
        if not result.get("ok"):
            messages = {
                "NOT_LEADER": t("party_not_leader", lang),
                "ALREADY_MEMBER": t("party_in", lang),
                "FULL": t("party_full", lang),
            }
            await ctx.reply(
                messages.get(result.get("reason"), f"❌ {result.get('reason')}")
            )
            return
        await ctx.save_db()
        await ctx.reply(
            t("party_invited", lang, display_name(ctx.gdb, found["id"], "Player"))
        )
        return
    if action in ("accept", "terima"):
        result = accept_invite(ctx.gdb, ctx.primary_id, char)
        if not result.get("ok"):
            messages = {
                "IN_PARTY": t("party_in", lang),
                "NO_INVITE": t("party_no_invite", lang),
                "FULL": t("party_full", lang),
            }
            await ctx.reply(
                messages.get(result.get("reason"), f"❌ {result.get('reason')}")
            )
            return
        await ctx.save_db()
        await ctx.reply(t("party_accepted", lang))
        return
    if action in ("leave", "keluar"):
        result = leave_party(ctx.gdb, ctx.primary_id, char)
        if not result.get("ok"):
            await ctx.reply(t("party_no", lang))
            return
        await ctx.save_db()
        await ctx.reply(t("party_left", lang))
        return
    await ctx.reply("*.party* · create · invite · accept · leave")


PLUGIN = (
    plugin("party", "tim")
    .in_("rpg")
    .desc("Party system — create, invite, accept, leave")
    .prefix_only()
    .cooldown(2)
    .signal(
        "User wants party create invite accept leave",
        [
            ".party",
            ".party create",
            ".party invite @user",
            ".party accept",
            ".party leave",
        ],
    )
    .run(run)
)

from src.core.plugin import plugin
from src.rpg import (
    CLASSES,
    CLASS_LIST,
    create_character,
    format_aether,
    has_character,
    pick_lang,
    safe_char_name,
    t,
)
from src.rpg.guard import require_char


async def run(sock, ctx):
    user = (ctx.gdb.get("users") or {}).get(ctx.primary_id)
    if not user:
        return
    if not user.get("registered"):
        await ctx.reply(t("not_registered", "id") + "\n\n" + t("not_registered", "en"))
        return
    if has_character(user):
        await ctx.reply(
            t("already_started", (user.get("rpg") or {}).get("lang") or "id")
        )
        return
    parts = (ctx.body or "").strip().split()[1:]
    class_raw = (parts[0] if parts else "").lower()
    lang_raw = parts[1] if len(parts) > 1 else ""
    if not class_raw or class_raw not in CLASS_LIST:
        lines = "\n".join(
            f"  {CLASSES[cid]['emoji']} *.start {cid} id*  /  *.start {cid} en*"
            for cid in CLASS_LIST
        )
        await ctx.reply(
            "\n".join(
                [
                    "⚔️ *Create Character / Buat Karakter*",
                    "",
                    "Format: *.start <class> <lang>*",
                    "",
                    "*Classes:*",
                    lines,
                    "",
                    "*lang* = `id` (Indonesia) or `en` (English)",
                    "",
                    "Example:",
                    "*.start swordman id*",
                    "*.start mage en*",
                ]
            )
        )
        return
    lang = pick_lang(lang_raw)
    if not lang:
        await ctx.reply(t("invalid_lang", "id") + "\n" + t("invalid_lang", "en"))
        return
    name = safe_char_name(
        {},
        {"username": user.get("username"), "name": user.get("name") or ctx.pushname},
        "Adventurer",
    )
    char = create_character(user, class_raw, lang, name)
    await ctx.save_db()
    cls = CLASSES[class_raw]
    await ctx.reply(
        t(
            "start_success",
            lang,
            char["name"],
            cls["name"][lang],
            format_aether(char["aether"]),
        )
    )


PLUGIN = (
    plugin("start", "create", "buatkarakter")
    .in_("rpg")
    .desc("Create RPG character")
    .prefix_only()
    .cooldown(5)
    .signal(
        "User wants to create RPG character or start the game",
        [".start swordman id", ".start mage en", ".create archer id"],
    )
    .run(run)
)

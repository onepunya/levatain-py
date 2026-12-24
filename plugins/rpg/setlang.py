from src.core.plugin import plugin
from src.rpg import pick_lang, set_language, t
from src.rpg.guard import require_char


async def run(sock, ctx):
    ready = await require_char(ctx)
    if not ready:
        return
    _user, char, _lang = ready
    parts = (ctx.body or "").strip().split()[1:]
    lang = pick_lang(parts[0] if parts else "")
    if not lang:
        current = "English" if char.get("lang") == "en" else "Indonesia"
        await ctx.reply(
            "\n".join(
                [
                    "🌐 *RPG Language / Bahasa RPG*",
                    "",
                    f"Current: *{current}*",
                    "",
                    "Usage:",
                    "*.setlang en*  — English",
                    "*.setlang id*  — Indonesia",
                ]
            )
        )
        return
    set_language(char, lang)
    await ctx.save_db()
    await ctx.reply(t("lang_changed", lang))


PLUGIN = (
    plugin("setlang", "rpgLang", "bahasa")
    .in_("rpg")
    .desc("Change RPG language (en/id)")
    .prefix_only()
    .signal(
        "User wants to change RPG language",
        [".setlang en", ".setlang id", ".bahasa id"],
    )
    .run(run)
)

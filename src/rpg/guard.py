from src.rpg.character import get_character
from src.rpg.i18n import t


async def require_char(ctx):
    user = (ctx.gdb.get("users") or {}).get(ctx.primary_id)
    if not user:
        return None
    if not user.get("registered"):
        await ctx.reply(t("not_registered", "id") + "\n\n" + t("not_registered", "en"))
        return None
    char = get_character(user)
    if not char:
        await ctx.reply(t("no_character", "id"))
        return None
    return user, char, char.get("lang") or "id"

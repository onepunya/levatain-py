from src.core.plugin import plugin
from src.rpg import build_profile
from src.rpg.guard import require_char


async def run(sock, ctx):
    ready = await require_char(ctx)
    if not ready:
        return
    user, char, _lang = ready
    await ctx.reply(build_profile(char, user.get("username") or ctx.pushname))


PLUGIN = (
    plugin("profile", "me", "profil", "char")
    .in_("rpg")
    .desc("View RPG character profile")
    .prefix_only()
    .signal(
        "User wants to see RPG profile or character stats",
        [".profile", ".me", ".profil"],
    )
    .run(run)
)

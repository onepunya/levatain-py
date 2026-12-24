from src.core.plugin import plugin
from src.rpg import build_leaderboard_text, find_player_rank, format_aether
from src.rpg.guard import require_char


async def run(sock, ctx):
    user = (ctx.gdb.get("users") or {}).get(ctx.primary_id)
    if not user:
        return
    if not user.get("registered"):
        from src.rpg import t

        await ctx.reply(t("not_registered", "id") + "\n\n" + t("not_registered", "en"))
        return
    char = (
        (user.get("rpg") or {})
        if user.get("rpg") and user["rpg"].get("class")
        else None
    )
    lang = (char or {}).get("lang") or "id"
    parts = (ctx.body or "").strip().split()[1:]
    type_raw = (parts[0] if parts else "").lower()
    board = "all"
    if type_raw in ("aether", "ae", "money", "uang"):
        board = "aether"
    elif type_raw in ("level", "lv", "lvl"):
        board = "level"
    elif type_raw in ("power", "pwr", "str", "kekuatan"):
        board = "power"
    text = build_leaderboard_text(ctx.gdb, board, lang)
    rank = find_player_rank(ctx.gdb, ctx.primary_id)
    if rank:
        me = rank["me"]
        text += (
            f"\n\n📍 *You / Kamu*\nLv {me['level']} · {format_aether(me['aether'])} · {me['power']} PWR\n"
            f"#{rank['level']} Level · #{rank['aether']} Aether · #{rank['power']} Power"
        )
    await ctx.reply(text)


PLUGIN = (
    plugin("leaderboard", "lb", "rank", "ranking", "top")
    .in_("rpg")
    .desc("RPG leaderboard — aether, level, power")
    .prefix_only()
    .cooldown(3)
    .signal(
        "User wants RPG leaderboard or ranking",
        [".leaderboard", ".lb", ".lb aether", ".rank power"],
    )
    .run(run)
)

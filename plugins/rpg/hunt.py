from src.core.plugin import plugin
from src.util.logger import logger
from src.rpg.levelup_image import levelup_png
from src.wa.progress import ProgressMessage
from src.rpg import (
    MONSTERS,
    MONSTER_LIST,
    can_hunt,
    format_aether,
    format_wait_short,
    get_item,
    is_hunting,
    resolve_battle,
    set_hunting,
    t,
)
from src.rpg.guard import require_char


async def send_levelup(ctx, char, lang, level_result):
    try:
        old, new = level_result["oldLevel"], level_result["newLevel"]
        await ctx.reply(
            {
                "image": levelup_png(char, old, new),
                "caption": t("level_up_caption", lang, old, new),
            }
        )
    except Exception as exc:
        logger.warn(f"[levelup] {exc}")


async def run(sock, ctx):
    ready = await require_char(ctx)
    if not ready:
        return
    _user, char, lang = ready
    if is_hunting(ctx.primary_id):
        await ctx.reply(t("hunt_busy", lang))
        return
    cooldown = can_hunt(char)
    if not cooldown.get("ok"):
        await ctx.reply(t("hunt_cooldown", lang, format_wait_short(cooldown["waitMs"])))
        return
    parts = (ctx.body or "").strip().split()[1:]
    preferred = (parts[0] if parts else "").lower() or None
    if preferred and preferred not in MONSTER_LIST:
        lines = "\n".join(
            f"  {MONSTERS[mid]['emoji']} *{mid}* (Lv {MONSTERS[mid]['minLevel']}–{MONSTERS[mid]['maxLevel']})"
            for mid in MONSTER_LIST
        )
        await ctx.reply(
            "\n".join(
                [
                    "*Available monsters:*" if lang == "en" else "*Monster tersedia:*",
                    lines,
                    "",
                    (
                        "Usage: *.hunt* or *.hunt <monster>*"
                        if lang == "en"
                        else "Cara: *.hunt* atau *.hunt <monster>*"
                    ),
                ]
            )
        )
        return
    set_hunting(ctx.primary_id, True)
    try:
        await ctx.typing()
        bar = ProgressMessage(sock, ctx.chat, quoted=ctx.raw)
        await bar.start(t("hunt_search", lang))
        result = resolve_battle(char, preferred)
        if result.get("error") == "TOO_WEAK":
            monster = result["monster"]
            name = monster["name"].get(lang) or monster["name"]["en"]
            await ctx.reply(t("hunt_too_weak", lang, name, monster["minLevel"]))
            return
        monster = result["monster"]
        mon_name = monster["name"].get(lang) or monster["name"]["en"]
        await bar.done(t("hunt_found", lang, monster["emoji"], mon_name, monster["hp"]))
        await ctx.save_db()
        if result["won"]:
            text = t(
                "hunt_win",
                lang,
                monster["emoji"],
                mon_name,
                result["expGain"],
                format_aether(result["aetherGain"]),
                result["turns"],
            )
        elif result["fled"]:
            text = t("hunt_flee", lang, monster["emoji"], mon_name, result["expGain"])
        else:
            text = t("hunt_lose", lang, monster["emoji"], mon_name, result["expGain"])
        if result.get("drops"):
            names = []
            for item_id in result["drops"]:
                item = get_item(item_id)
                names.append(
                    f"{item['emoji']} {item['name'].get(lang) or item['name']['en']}"
                    if item
                    else item_id
                )
            text += "\n" + t("drop_line", lang, ", ".join(names))
        level_result = result.get("levelResult") or {}
        if level_result.get("leveled"):
            text += f"\n\n🎉 *LEVEL UP!* {level_result['oldLevel']} → {level_result['newLevel']}"
        await ctx.reply(text)
        if level_result.get("leveled"):
            await send_levelup(ctx, char, lang, level_result)
    except Exception as exc:
        await ctx.reply(f"❌ {exc or 'Hunt failed'}")
    finally:
        set_hunting(ctx.primary_id, False)


PLUGIN = (
    plugin("hunt", "berburu", "battle", "fight")
    .in_("rpg")
    .desc("Hunt monsters for EXP and Aether")
    .prefix_only()
    .cooldown(3)
    .signal(
        "User wants to hunt monsters or battle in RPG",
        [".hunt", ".hunt slime", ".berburu", ".battle wolf"],
    )
    .run(run)
)

from src.core.plugin import plugin
from src.rpg.levelup_image import levelup_png
from src.util.logger import logger
from src.rpg import build_quest_text, claim_quest, ensure_quests, format_aether, t
from src.rpg.guard import require_char


async def run(sock, ctx):
    ready = await require_char(ctx)
    if not ready:
        return
    _user, char, lang = ready
    ensure_quests(char)
    parts = (ctx.body or "").strip().split()[1:]
    action = (parts[0] if parts else "").lower()
    quest_id = (parts[1] if len(parts) > 1 else "").lower()
    if action in ("claim", "klaim"):
        if not quest_id:
            await ctx.reply(t("quest_need", lang))
            return
        result = claim_quest(char, quest_id)
        if not result.get("ok"):
            messages = {
                "INVALID": t("quest_need", lang),
                "CLAIMED": t("quest_claimed", lang),
                "INCOMPLETE": t(
                    "quest_incomplete", lang, result.get("prog"), result.get("target")
                ),
            }
            await ctx.reply(
                messages.get(result.get("reason"), f"❌ {result.get('reason')}")
            )
            return
        await ctx.save_db()
        name = result["def"]["name"].get(lang) or result["def"]["name"]["en"]
        text = t(
            "quest_claim_ok", lang, name, result["exp"], format_aether(result["aether"])
        )
        level_result = result.get("levelResult") or {}
        if level_result.get("leveled"):
            text += f"\n🎉 LEVEL UP! {level_result['oldLevel']} → {level_result['newLevel']}"
        await ctx.reply(text)
        if level_result.get("leveled"):
            try:
                before, after = level_result["oldLevel"], level_result["newLevel"]
                await ctx.reply(
                    {
                        "image": levelup_png(char, before, after),
                        "caption": t("level_up_caption", lang, before, after),
                    }
                )
            except Exception as exc:
                logger.warn(f"[levelup] {exc}")
        return
    await ctx.reply(
        "\n".join(
            [
                t("quest_title", lang),
                "━━━━━━━━━━━━━━━━",
                build_quest_text(char, lang),
                "━━━━━━━━━━━━━━━━",
                t("quest_need", lang),
            ]
        )
    )


PLUGIN = (
    plugin("quest", "quests", "misi")
    .in_("rpg")
    .desc("View or claim daily quests")
    .prefix_only()
    .cooldown(2)
    .signal("User wants to see or claim RPG quests", [".quest", ".quest claim hunt_3"])
    .run(run)
)

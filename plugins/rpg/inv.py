from src.core.plugin import plugin
from src.rpg import (
    MAX_INVENTORY,
    build_equipment_text,
    build_inventory_text,
    ensure_inv,
    inv_count,
    t,
)
from src.rpg.guard import require_char


async def run(sock, ctx):
    ready = await require_char(ctx)
    if not ready:
        return
    _user, char, lang = ready
    ensure_inv(char)
    used = inv_count(char)
    text = "\n".join(
        [
            t("inv_title", lang),
            "━━━━━━━━━━━━━━━━",
            t("inv_slots", lang, used, MAX_INVENTORY),
            "",
            "*Equipment*",
            build_equipment_text(char, lang),
            "",
            "*Items*",
            build_inventory_text(char, lang),
            "━━━━━━━━━━━━━━━━",
            "*.equip <id>*  ·  *.unequip <slot>*",
        ]
    )
    await ctx.reply(text)


PLUGIN = (
    plugin("inv", "inventory", "bag", "tas")
    .in_("rpg")
    .desc("View inventory and equipment")
    .prefix_only()
    .signal("User wants to see inventory or bag", [".inv", ".inventory", ".bag"])
    .run(run)
)

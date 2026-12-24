from src.core.plugin import plugin
from src.rpg import (
    CLASSES,
    CLASS_LIST,
    DAILY_AETHER,
    GUILD_CREATE_COST,
    MONSTERS,
    MONSTER_LIST,
    STARTING_AETHER,
    format_aether,
)


async def run(sock, ctx):
    class_lines = "\n".join(
        f"  {CLASSES[cid]['emoji']} *{CLASSES[cid]['name']['en']}*"
        for cid in CLASS_LIST
    )
    mon_lines = "\n".join(
        f"  {MONSTERS[mid]['emoji']} *{mid}* Lv{MONSTERS[mid]['minLevel']}–{MONSTERS[mid]['maxLevel']}"
        for mid in MONSTER_LIST
    )
    text = "\n".join(
        [
            f"⚔️ *{ctx.settings.bot_persona.upper()} RPG*",
            "━━━━━━━━━━━━━━━━━━━━",
            "🇬🇧 Toram-inspired economy & RPG",
            "🇮🇩 Ekonomi & RPG inspirasi Toram",
            "",
            "*Classes*",
            class_lines,
            "",
            "*Monsters*",
            mon_lines,
            "",
            f"💰 Start {format_aether(STARTING_AETHER)} · Daily {format_aether(DAILY_AETHER)}",
            f"🏰 Guild create: {format_aether(GUILD_CREATE_COST)}",
            "",
            "*Commands*",
            "*.start* *.profile* *.daily* *.balance* *.setlang*",
            "*.hunt* *.inv* *.equip* *.unequip*",
            "*.shop* *.buy* *.sell* *.pay* *.give*",
            "*.quest* *.party* *.guild* *.lb* *.bank* *.judi*",
        ]
    )
    await ctx.reply(text)


PLUGIN = (
    plugin("rpg")
    .in_("rpg")
    .desc("RPG — info & overview (EN + ID)")
    .prefix_only()
    .signal(
        "User asks about RPG system or wants RPG info",
        [".rpg", "apa itu rpg", "how does rpg work"],
    )
    .run(run)
)

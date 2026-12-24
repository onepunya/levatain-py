import json
import time

from src.ai.client import chat
from src.core.plugin import plugin
from src.wa.messages import msg

RARITIES = [
    "Common",
    "Uncommon",
    "Rare",
    "Epic",
    "Legendary",
    "Mythic",
    "Cursed",
    "Chaotic",
]
SYSTEM = (
    'Invent an ABSURD spirit companion called a "khodam" for a comedy WhatsApp bot. '
    "Mix everyday objects, animals, jobs, internet culture, food and mythology. Write in English. "
    'Reply ONLY with valid JSON: {"name":"3-8 words","emoji":"one emoji","rarity":"'
    + "|".join(RARITIES)
    + '","lore":"2-3 short sentences","abilities":["..."],"personality":"1-2 short sentences"}'
)


def normalize(name):
    return " ".join(str(name or "").lower().split())


def parse(text):
    try:
        data = json.loads(text[text.index("{") : text.rindex("}") + 1])
        name = str(data["name"]).strip()
        abilities = [
            str(item).strip() for item in data["abilities"] if str(item).strip()
        ][:5]
    except (ValueError, KeyError, TypeError):
        return None
    if not 3 <= len(name) <= 80 or not abilities:
        return None
    rarity = str(data.get("rarity") or "").strip().title()
    return {
        "name": name,
        "emoji": str(data.get("emoji") or "👻")[:8],
        "rarity": rarity if rarity in RARITIES else "Chaotic",
        "lore": str(data.get("lore") or "A being beyond mortal comprehension.")[:400],
        "abilities": abilities,
        "personality": str(data.get("personality") or "Unpredictable.")[:220],
    }


def render(label, khodam, own):
    who = "Your" if own else f"*{label}*'s"
    abilities = "\n".join(f"• {item}" for item in khodam["abilities"])
    return (
        f"🔮 *Khodam Check*\n\n👤 {who} khodam: {khodam['emoji']} *{khodam['name']}*\n"
        f"🏅 Rarity: *{khodam['rarity']}*\n\n📖 *Lore*\n{khodam['lore']}\n\n"
        f"⚔️ *Abilities*\n{abilities}\n\n🧠 *Personality*\n{khodam['personality']}"
    )


async def generate(taken):
    used = "\n".join(f"- {name}" for name in list(taken)[:80]) or "none"
    for _ in range(3):
        raw = await chat(
            [
                {
                    "role": "user",
                    "content": f"Invent one new khodam. Names already taken:\n{used}",
                }
            ],
            SYSTEM,
        )
        khodam = parse(raw)
        if khodam and normalize(khodam["name"]) not in taken:
            return khodam
    raise RuntimeError("Failed to generate a unique khodam")


async def run(sock, ctx):
    target = (
        str(ctx.mentioned_jid[0])
        if ctx.mentioned_jid
        else str((ctx.quoted or {}).get("sender") or ctx.primary_id)
    )
    own = target.split("@")[0] == str(ctx.primary_id).split("@")[0]
    key = ctx.primary_id if own else target
    user = ctx.db["users"].get(key)
    if user is None:
        await ctx.reply("❌ User not found. They need to interact with the bot first.")
        return
    label = user.get("name") or (ctx.pushname if own else f"+{target.split('@')[0]}")
    if user.get("khodam"):
        await ctx.reply(
            {
                "text": render(label, user["khodam"], own),
                "mentions": [] if own else [target],
            }
        )
        return
    if not own:
        await ctx.reply(
            {"text": f"❌ *{label}* has no khodam yet.", "mentions": [target]}
        )
        return
    await ctx.typing()
    registry = ctx.db.setdefault("khodamTaken", {})
    try:
        khodam = await generate(registry)
        name = normalize(khodam["name"])
        if name in registry:
            raise RuntimeError("That name was just claimed, try again.")
        user["khodam"] = {**khodam, "assignedAt": int(time.time() * 1000)}
        registry[name] = key
        await ctx.save_db()
        await ctx.reply(render(label, khodam, True))
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("cekhodam", "khodam", "mykhodam")
    .in_("fun")
    .desc("Check your spiritual khodam")
    .prefix_only()
    .cooldown(8)
    .signal("User wants to check their khodam", ["cekhodam", "my khodam"])
    .run(run)
)

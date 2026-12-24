import re

from src.ai.client import lang_name, translate
from src.core.plugin import plugin
from src.wa.messages import msg


async def run(sock, ctx):
    args = ctx.raw_args.strip()
    first = args.split()[0] if args else ""
    target = lang_name(first) if re.fullmatch(r"[a-zA-Z]{2}", first) else None
    inline = args[len(first) :].strip() if target else args
    text = inline or ((ctx.quoted or {}).get("text") or "").strip()
    if not text:
        await ctx.reply(msg("need.translate"))
        return
    target_name = target or "English"
    await ctx.typing()
    try:
        result = await translate(text, target_name)
        await ctx.reply(f"{result}\n\n_→ {target_name} · AI_")
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("tr", "terjemah", "translate")
    .in_("ai")
    .desc("Translate text with AI. Example: .tr id good morning")
    .prefix_only()
    .cooldown(4)
    .signal(
        "User asks to translate text into another language",
        ["terjemahkan ke inggris", "translate this to japanese"],
    )
    .run(run)
)

import random

from src.ai.client import chat
from src.core.plugin import plugin

FALLBACK = {
    "truth": [
        "Who is your crush right now?",
        "What is the cringiest chat you have ever sent to your crush?",
        "How late have you ever stalked an ex?",
    ],
    "dare": [
        "Send a 15-second voice note singing a sad song to the group.",
        'Change your WhatsApp name to "Drama King/Queen" for 1 hour.',
        "Send a funny selfie to the group right now.",
    ],
}

SYSTEM = (
    "You generate Truth or Dare prompts for a casual WhatsApp group.\n"
    "Reply with ONLY one question or dare sentence, no intro, no quotes, no extra text."
)


async def generate(kind, name):
    ask = "light TRUTH question" if kind == "truth" else "safe easy DARE"
    result = await chat(
        [{"role": "user", "content": f'Create ONE funny {ask} for "{name}"'}], SYSTEM
    )
    cleaned = result.strip().strip("\"' ")
    if not cleaned or len(cleaned) > 300:
        raise ValueError("Invalid AI response")
    return cleaned


async def run(sock, ctx):
    kind = ctx.command if ctx.command in FALLBACK else random.choice(list(FALLBACK))
    label = "🤔 TRUTH" if kind == "truth" else "🔥 DARE"
    try:
        question = await generate(kind, ctx.pushname or "someone")
    except Exception:
        question = random.choice(FALLBACK[kind])
    await ctx.reply(f"{label}\n\n*{ctx.pushname or 'You'}* got:\n_{question}_")


PLUGIN = (
    plugin("tod", "truth", "dare")
    .in_("fun")
    .desc("Truth or Dare")
    .show_all_aliases()
    .cooldown(3)
    .signal("User wants to play truth or dare", ["tod", "truth", "dare"])
    .run(run)
)

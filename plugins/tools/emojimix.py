import re

import httpx

from src.core.plugin import plugin
from src.util.sticker import make_sticker

API = "https://emojik.vercel.app/s/{}_{}?size=512"
# Satu emoji utuh, termasuk warna kulit, variation selector, dan gabungan ZWJ.
_ONE = r"[\U0001F000-\U0001FAFF\u2300-\u2BFF][\uFE0F\U0001F3FB-\U0001F3FF]*"
EMOJI = re.compile(rf"{_ONE}(?:\u200D{_ONE})*")


def pick(text: str) -> list[str]:
    return EMOJI.findall(text or "")[:2]


async def run(sock, ctx):
    pair = pick(ctx.raw_args)
    if len(pair) < 2:
        await ctx.reply("❌ Send two emojis.\n\nExample: *.emojimix 😂+🔥*")
        return
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        res = await client.get(API.format(*pair))
    if res.status_code != 200 or not res.headers.get("content-type", "").startswith("image/"):
        await ctx.reply(f"❌ {pair[0]} + {pair[1]} is not available, try other emojis.")
        return
    sticker = await make_sticker(
        res.content,
        sticker_type="image",
        mimetype="image/png",
        pack=ctx.settings.sticker_pack,
        author=ctx.pushname or ctx.settings.sticker_author,
        mode="orig",
    )
    await ctx.send({"sticker": sticker})


PLUGIN = (
    plugin("emojimix", "mix")
    .in_("tools")
    .desc("Mix two emojis into a sticker (Emoji Kitchen)")
    .prefix_only()
    .signal("User asks to mix or combine two emojis into a sticker", ["emojimix 😂+🔥"])
    .run(run)
)

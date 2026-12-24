import html
import re
from urllib.parse import quote

import httpx

from src.core.plugin import plugin
from src.wa.messages import msg

PATTERN = re.compile(
    r'<div class="emoji-ctn"\s*style="([^"]*)">\s*<div class="emoji"\s*>([\s\S]*?)</div>'
)


async def search(query, limit=15):
    slug = re.sub(r"\s+", "-", query.strip().lower().replace("-", "--"))
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        response = await client.get(
            f"https://emojidb.org/{quote(slug)}-emojis",
            headers={
                "User-Agent": "Mozilla/5.0 (Linux; Android 10) Chrome/120 Mobile Safari/537.36"
            },
        )
    response.raise_for_status()
    results = [
        html.unescape(value.strip())
        for style, value in PATTERN.findall(response.text)
        if value.strip() and not re.search(r"display:\s*none", style, re.I)
    ]
    if not results and "No emojis found" not in response.text:
        raise RuntimeError("No results, the emojidb.org page may have changed.")
    return results[:limit]


async def run(sock, ctx):
    query = ctx.raw_args
    if not query:
        await ctx.reply(msg("emo.usage"))
        return
    await ctx.typing()
    try:
        results = await search(query)
        if not results:
            await ctx.reply(msg("emo.not_found", {"query": query}))
            return
        listing = "\n".join(
            f"{index}. {value}" for index, value in enumerate(results, 1)
        )
        await ctx.reply(
            msg("emo.result", {"query": query, "count": len(results), "list": listing})
        )
    except Exception as exc:
        await ctx.reply(msg("fail.emoji", {"msg": exc}))


PLUGIN = (
    plugin("emoticon", "emoji", "emo", "kaomoji")
    .in_("fun")
    .desc("Search emoji or kaomoji")
    .prefix_only()
    .cooldown(4)
    .signal(
        "User asks for emoji, emoticon, or kaomoji by keyword",
        ["find cat emoji", "kaomoji love"],
    )
    .run(run)
)

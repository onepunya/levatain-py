import asyncio
import random
import re
from urllib.parse import quote

import httpx

from src.core.plugin import plugin

BASE = "https://www.zerochan.net"
AGENT = "Levatain-MD - Foxy"
USAGE = "🎴 *Zerochan*\n\n• *.zc endfield* (3 random images)\n• *.zc genshin impact -n 5* (max 5)\n• *.zc 4012345* (by ID)"


def parse_input(value):
    count = 3
    found = re.search(r"(?:^|\s)-n\s*=?\s*(\d+)(?=\s|$)", value, re.I)
    if found:
        count = min(5, max(1, int(found.group(1))))
        value = value.replace(found.group(0), " ")
    return " ".join(value.split()), count


def list_ids(page):
    return re.findall(r'<li[^>]*\bdata-id="(\d+)"', page)


async def fetch(client, url):
    await asyncio.sleep(1.1)
    response = await client.get(url)
    if response.status_code == 503 and "Checking browser" in response.text:
        raise RuntimeError("Zerochan asks for browser verification, try again later.")
    return response


async def image(client, image_id):
    response = await fetch(client, f"{BASE}/{image_id}?json")
    response.raise_for_status()
    found = re.search(r'"(?:large|full)"\s*:\s*"([^"]+)"', response.text)
    if not found:
        raise RuntimeError("Image URL not found")
    url = found.group(1).replace("\\/", "/")
    picture = await client.get(url, headers={"Referer": f"{BASE}/{image_id}"})
    picture.raise_for_status()
    return picture.content


async def run(sock, ctx):
    query, count = parse_input(ctx.raw_args or "")
    if not query:
        await ctx.reply(USAGE)
        return
    await ctx.typing()
    try:
        async with httpx.AsyncClient(
            timeout=40, follow_redirects=True, headers={"User-Agent": AGENT}
        ) as client:
            if re.fullmatch(r"\d{3,}", query):
                ids = [query]
            else:
                response = await fetch(client, f"{BASE}/search?q={quote(query)}")
                ids = list_ids(response.text)
                ids = random.sample(ids, min(count, len(ids)))
            if not ids:
                raise RuntimeError(f'No images for "{query}".')
            sent = 0
            last = None
            for image_id in ids:
                try:
                    data = await image(client, image_id)
                    await ctx.reply(
                        {
                            "image": data,
                            "caption": f"🎴 *#{image_id}*\n{BASE}/{image_id}",
                        }
                    )
                    sent += 1
                except Exception as exc:
                    last = exc
            if not sent:
                raise last
    except Exception as exc:
        await ctx.reply(f"❌ Zerochan failed: {exc}")


PLUGIN = (
    plugin("zerochan", "zc")
    .in_("download")
    .desc("Search anime images from Zerochan")
    .prefix_only()
    .cooldown(15)
    .signal(
        "User asks to search anime images from Zerochan",
        ["zerochan endfield", "zc genshin impact"],
    )
    .run(run)
)

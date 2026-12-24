import asyncio
import base64
import json
import re
from urllib.parse import quote

import httpx

from src.core.plugin import plugin
from src.media.mediaLimit import send_remote_media
from src.wa.messages import msg

AGENT = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Mobile Safari/537.36"
PINDL_HEADERS = {
    "accept": "*/*",
    "origin": "https://www.pinflik.com",
    "referer": "https://www.pinflik.com/",
    "user-agent": AGENT,
}


async def curl(url, headers):
    args = ["curl", "-sS", "--fail", "--max-time", "25", "--compressed"]
    for name, value in headers.items():
        args += ["-H", f"{name}: {value}"]
    process = await asyncio.create_subprocess_exec(
        *args, url, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    output, error = await process.communicate()
    if process.returncode:
        raise RuntimeError(error.decode(errors="ignore")[:200])
    return output.decode()


async def download(client, url):
    if "pin.it" in url:
        url = str((await client.get(url)).url)
    url = url if url.endswith("/") else f"{url}/"
    token = "a" + base64.b64encode(base64.b64encode(url.encode())).decode()
    target = f"https://pindl.directget.online/get-info?url={quote(url, safe='')}&token={token}"
    response = await client.get(target, headers=PINDL_HEADERS)
    if response.status_code == 403:
        return json.loads(await curl(target, PINDL_HEADERS))
    response.raise_for_status()
    return response.json()


async def search(client, query):
    home = await client.get("https://id.pinterest.com/")
    token = home.cookies.get("csrftoken") or "4b99c664d3befbbc8e8a86c367936b38"
    payload = {
        "options": {
            "query": query,
            "scope": "pins",
            "rs": "rs",
            "redux_normalize_feed": True,
        },
        "context": {},
    }
    response = await client.post(
        "https://id.pinterest.com/resource/BaseSearchResource/get/",
        data={
            "source_url": f"/search/pins/?q={quote(query)}&rs=rs",
            "data": json.dumps(payload),
        },
        headers={
            "accept": "application/json, text/javascript, */*; q=0.01",
            "referer": f"https://id.pinterest.com/search/pins/?q={quote(query)}",
            "x-csrftoken": token,
            "x-requested-with": "XMLHttpRequest",
        },
    )
    response.raise_for_status()
    found = ((response.json().get("resource_response") or {}).get("data") or {}).get(
        "results"
    ) or []
    results = []
    for item in found:
        images = item.get("images") or {}
        url = next(
            (
                images[key]["url"]
                for key in ("orig", "736x", "474x", "236x")
                if images.get(key)
            ),
            None,
        )
        if url:
            results.append((item.get("id"), url))
    return results[:6]


async def run(sock, ctx):
    value = ctx.raw_args
    if not value:
        await ctx.reply(
            msg("need.url.pin")
            + "Example:\n• *.pin https://pin.it/xxxxx*\n• *.pin kucing lucu*"
        )
        return
    await ctx.typing()
    try:
        async with httpx.AsyncClient(
            timeout=25, follow_redirects=True, headers={"user-agent": AGENT}
        ) as client:
            if re.search(r"pin\.it|pinterest\.com", value, re.I):
                await ctx.reply(msg("wait.download_pin"))
                result = await download(client, value)
                data = result.get("data") or {}
                if not result.get("success") or not data.get("url"):
                    raise RuntimeError(result.get("message") or "Media not found.")
                kind = "video" if data.get("type") == "video" else "image"
                caption = f"📌 *{data.get('title') or 'Pinterest'}*"
                if data.get("author"):
                    caption += f"\nby {data['author']}"
                await send_remote_media(
                    sock, ctx.chat, data["url"], kind, caption, quoted=ctx.raw
                )
                return
            await ctx.reply(msg("wait.search_pin_q", {"q": value}))
            results = await search(client, value)
        if not results:
            raise RuntimeError("Image not found. Try another keyword.")
        for index, (pin_id, url) in enumerate(results):
            caption = f"https://www.pinterest.com/pin/{pin_id}/"
            if index == 0:
                caption = (
                    f'📌 *Search results: "{value}"*\n'
                    f"_Reply *.pin <link>* using a link below to download versi original_\n{caption}"
                )
            await send_remote_media(
                sock, ctx.chat, url, "image", caption, quoted=ctx.raw
            )
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("pinterest", "pin")
    .in_("download")
    .desc("Download from Pinterest or search images")
    .prefix_only()
    .signal(
        "User asks to download a Pinterest link or search Pinterest images",
        ["pin https://pin.it/xxxxx", "pin kucing lucu"],
    )
    .run(run)
)

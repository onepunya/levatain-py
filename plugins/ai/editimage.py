import asyncio
import random
import re

import httpx

from src.config import config_ref
from src.core.plugin import plugin
from src.wa.messages import msg

API = "https://api.magichour.ai/v1"
BLOCKED = re.compile(
    r"nud|naked|undress|topless|lingerie|bikini|underwear|sex|porn|breast|nipple|genital|bugil|telanjang|lepas\s*baju|buka\s*baju|seksi",
    re.I,
)


async def edit(data, mimetype, prompt, key):
    extension = "png" if "png" in mimetype else "webp" if "webp" in mimetype else "jpg"
    headers = {"Authorization": f"Bearer {key}"}
    async with httpx.AsyncClient(timeout=90) as client:
        response = await client.post(
            f"{API}/files/upload-urls",
            headers=headers,
            json={"items": [{"type": "image", "extension": extension}]},
        )
        response.raise_for_status()
        item = response.json()["items"][0]
        (await client.put(item["upload_url"], content=data)).raise_for_status()
        response = await client.post(
            f"{API}/ai-image-editor",
            headers=headers,
            json={
                "name": "Bot Edit",
                "image_count": 1,
                "model": "flux-2-klein",
                "aspect_ratio": "auto",
                "resolution": "640px",
                "style": {"prompt": prompt},
                "assets": {"image_file_paths": [item["file_path"]]},
            },
        )
        response.raise_for_status()
        project = response.json()["id"]
        for _ in range(15):
            await asyncio.sleep(5)
            result = (
                await client.get(f"{API}/image-projects/{project}", headers=headers)
            ).json()
            status = str(result.get("status", "")).lower()
            if status == "complete" and result.get("downloads"):
                return result["downloads"][0]["url"]
            if status in ("error", "canceled"):
                raise RuntimeError((result.get("error") or {}).get("message") or status)
    raise RuntimeError("Timed out, the AI server is busy.")


async def run(sock, ctx):
    prompt = ctx.raw_args
    if not prompt:
        await ctx.reply(msg("need.editimage"))
        return
    if BLOCKED.search(prompt):
        await ctx.reply("❌ This kind of edit is not allowed.")
        return
    keys = config_ref().magic_hour_keys
    if not keys:
        await ctx.reply(msg("fail.feature_magic"))
        return
    try:
        media = await ctx.download("image")
        if not media:
            await ctx.reply(msg("need.image"))
            return
        await ctx.reply(msg("wait.upload_ai"))
        # Arahkan model supaya hanya mengubah bagian yang diminta, bukan semua orang.
        guided = (
            f"{prompt}. Edit only the requested subject or area. "
            "Keep every other person, face and the background exactly the same."
        )
        url = await edit(
            media["buffer"], media["mimetype"], guided, random.choice(keys)
        )
        await ctx.reply(
            {"image": url, "caption": f"🎨 *AI Image Editor*\n\n*Prompt:* {prompt}"}
        )
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("editimage", "aiedit")
    .in_("ai")
    .desc("Edit an image with an AI prompt")
    .prefix_only()
    .signal(
        "User asks to edit an image with AI",
        ["editimage add black glasses", "aiedit change background to beach"],
    )
    .run(run)
)

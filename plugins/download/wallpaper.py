from src.api.download import search_wallhaven
from src.core.plugin import plugin
from src.media.mediaLimit import send_remote_media

DEFAULT_QUERY = "anime"
MAX_ITEMS = 3


async def run(sock, ctx):
    query = ctx.raw_args.strip() or DEFAULT_QUERY
    await ctx.typing()
    await ctx.reply(f'⏳ Searching Wallhaven HD wallpapers for "{query}"...')
    try:
        results = await search_wallhaven(query)
        items = [item for item in results if item.get("hd_url")][:MAX_ITEMS]
        if not items:
            raise RuntimeError(f'No wallpapers found for "{query}".')
        for index, item in enumerate(items):
            caption = (
                f"🖼️ *Wallhaven HD: \"{query}\"* ({item.get('resolution') or 'HD'})\n{item.get('page_url') or item.get('hd_url')}"
                if index == 0
                else f"🖼️ *{item.get('resolution') or 'HD'}* — {item.get('page_url') or item.get('hd_url')}"
            )
            await send_remote_media(
                sock, ctx.chat, item["hd_url"], "image", caption, quoted=ctx.raw
            )
    except Exception as exc:
        await ctx.reply(f"❌ Failed to fetch wallpaper: {exc}")


PLUGIN = (
    plugin("wallpaper", "wp", "wallhaven")
    .in_("download")
    .desc("Search and send HD wallpapers from Wallhaven")
    .signal(
        "User asks to search or download HD wallpapers from Wallhaven",
        ["wallpaper anime", "wp cyberpunk", "wallhaven landscape"],
    )
    .run(run)
)

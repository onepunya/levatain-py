from src.api.media import tourl
from src.core.plugin import plugin
from src.util.utils import mime_from_name
from src.wa.messages import msg

LABELS = {
    "image": "🖼️ Image",
    "video": "🎬 Video",
    "audio": "🎵 Audio",
    "sticker": "🪄 Sticker",
    "document": "📄 Document",
}


async def run(sock, ctx):
    result = await ctx.download("image", "video", "audio", "sticker", "document")
    if not result:
        await ctx.reply(msg("need.media_full"))
        return
    await ctx.typing()
    await ctx.reply(msg("wait.upload"))
    try:
        mimetype = (
            result.get("mimetype") or "image/webp"
            if result["type"] == "sticker"
            else result.get("mimetype") or ""
        )
        mimetype = mimetype or mime_from_name("file.bin")
        url = await tourl(result["buffer"], mimetype)
        label = LABELS.get(result["type"], "📁 File")
        await ctx.reply(msg("done.upload", {"label": label, "url": url}))
    except Exception as exc:
        await ctx.reply(msg("fail.upload", {"msg": exc}))


PLUGIN = (
    plugin("tourl", "geturl", "uploadfile")
    .in_("tools")
    .desc("Upload media and get its URL")
    .prefix_only()
    .signal(
        "User asks to upload a file, convert media to a link/url, or get a url from an image",
        ["tourl", "make this a link", "upload this image", "make url from this video"],
    )
    .run(run)
)

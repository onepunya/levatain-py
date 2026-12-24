from io import BytesIO

from PIL import Image

from src.core.plugin import plugin
from src.wa.messages import msg


def _to_png(buffer: bytes) -> bytes:
    """Sticker webp (termasuk animasi) diubah ke PNG agar bisa tampil sebagai gambar."""
    try:
        image = Image.open(BytesIO(buffer))
        if getattr(image, "is_animated", False):
            image.seek(0)
        frame = image.convert("RGBA")
        out = BytesIO()
        frame.save(out, format="PNG")
        return out.getvalue()
    except Exception:
        return buffer


async def run(sock, ctx):
    result = await ctx.download("sticker")
    if not result:
        await ctx.reply(msg("need.sticker"))
        return
    await ctx.typing()
    try:
        data = _to_png(result["buffer"])
        await ctx.reply({"image": data, "caption": msg("done.sticker_img")})
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("toimg")
    .in_("tools")
    .desc("Convert WhatsApp sticker to image")
    .prefix_only()
    .signal(
        "User asks to convert a sticker into an image or photo",
        ["convert this sticker to image", "toimg"],
    )
    .run(run)
)

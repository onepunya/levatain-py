import os
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont

from src.core.plugin import plugin
from src.util.sticker import make_sticker
from src.wa.messages import msg

FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
)


def _load_font(size: int):
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _wrap(text: str, max_chars: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        test = f"{current} {word}".strip()
        if len(test) > max_chars and current:
            lines.append(current)
            current = word
        else:
            current = test
    if current:
        lines.append(current)
    return lines or [""]


def _draw_block(draw, text: str, width: int, height: int, font_size: int, anchor: str):
    font = _load_font(font_size)
    max_chars = max(6, int(width / (font_size * 0.6)))
    lines = _wrap(text.upper(), max_chars)
    line_height = int(font_size * 1.15)
    stroke = max(1, int(font_size * 0.06))
    for index, line in enumerate(lines):
        if anchor == "top":
            y = int(font_size * 1.1) + index * line_height
        else:
            y = height - int(font_size * 0.4) - (len(lines) - 1 - index) * line_height
        draw.text(
            (width // 2, y),
            line,
            font=font,
            fill="white",
            stroke_width=stroke,
            stroke_fill="black",
            anchor="mm",
        )


async def run(sock, ctx):
    args = ctx.raw_args.strip()
    if not args:
        await ctx.reply(
            "❌ Provide the meme text.\n\n"
            "Format:\n"
            "*.smeme atas | bawah*\n"
            "*.smeme bawah saja*\n"
            "*.smeme | bawah saja*"
        )
        return
    parts = args.split("|")
    top = parts[0].strip() if len(parts) >= 2 else ""
    bottom = "|".join(parts[1:]).strip() if len(parts) >= 2 else parts[0].strip()
    if not top and not bottom:
        await ctx.reply(msg("need.text"))
        return
    result = await ctx.download("image", "sticker")
    if not result:
        await ctx.reply("❌ Send or reply to an image/sticker first.")
        return
    await ctx.typing()
    try:
        base = Image.open(BytesIO(result["buffer"])).convert("RGBA")
        width, height = base.size
        font_size = max(12, round(width * 0.11))
        draw = ImageDraw.Draw(base)
        if top:
            _draw_block(draw, top, width, height, font_size, "top")
        if bottom:
            _draw_block(draw, bottom, width, height, font_size, "bottom")
        out = BytesIO()
        base.save(out, format="PNG")
        buffer = await make_sticker(
            out.getvalue(),
            sticker_type="image",
            mimetype="image/png",
            pack=ctx.settings.sticker_pack,
            author=ctx.pushname or ctx.settings.sticker_author,
            mode="orig",
        )
        await ctx.send({"sticker": buffer})
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("smeme")
    .in_("tools")
    .desc("Make a meme sticker with your own top/bottom text")
    .prefix_only()
    .signal(
        "User asks to make a meme sticker with custom top/bottom text on an image or sticker",
        ["smeme welcome | guys", "smeme guys", "smeme | guys"],
    )
    .run(run)
)

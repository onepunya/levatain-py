"""Kartu level up PNG (padanan levelup-svg.js, digambar dengan Pillow)."""
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont

from src.config import config_ref
from src.rpg.currency import format_aether
from src.rpg.schema import CLASSES


def levelup_png(char: dict, old_level: int, new_level: int) -> bytes:
    width, height = 800, 450
    stops = ((15, 12, 41), (48, 43, 99), (36, 36, 62))
    strip = Image.new("RGB", (1, height))
    for y in range(height):
        pos = y / (height - 1) * 2
        low = min(int(pos), 1)
        strip.putpixel((0, y), tuple(int(a + (b - a) * (pos - low)) for a, b in zip(stops[low], stops[low + 1])))
    image = strip.resize((width, height))
    draw = ImageDraw.Draw(image)
    gold = (246, 211, 101)
    draw.rounded_rectangle((20, 20, 780, 430), radius=16, outline=gold, width=2)
    cls = CLASSES.get(char.get("class")) or {}
    name = (cls.get("name") or {}).get(char.get("lang")) or str(char.get("class") or "")
    persona = str(getattr(config_ref(), "bot_persona", "") or "")
    for text, y, size, color in (
        ("LEVEL UP!", 80, 46, gold),
        (str(char.get("name") or "Adventurer"), 140, 28, (224, 224, 255)),
        (name, 180, 22, (160, 160, 192)),
        (f"{old_level}  »  {new_level}", 260, 68, (255, 255, 255)),
        ("".join(c for c in format_aether(char.get("aether")) if c in "0123456789.,-") + " Aether", 335, 24, gold),
        (f"{persona} RPG · Aether", 398, 15, (112, 112, 160)),
    ):
        draw.text((width / 2, y), text, font=ImageFont.load_default(size=size), fill=color, anchor="mm")
    out = BytesIO()
    image.save(out, "PNG")
    return out.getvalue()

import io
from pathlib import Path

from PIL import Image

from src.util.logger import logger

SLOTS = ("loading", "done")
_uploaded: dict[str, tuple[float, object]] = {}


def folder(settings) -> Path:
    return Path(settings.database_path).parent / "indicator"


def path_of(settings, slot: str) -> Path:
    return folder(settings) / f"{slot}.webp"


def to_webp(data: bytes) -> bytes:
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return data
    image = Image.open(io.BytesIO(data)).convert("RGBA")
    image.thumbnail((512, 512))
    canvas = Image.new("RGBA", (512, 512))
    canvas.paste(image, ((512 - image.width) // 2, (512 - image.height) // 2))
    out = io.BytesIO()
    canvas.save(out, "WEBP")
    return out.getvalue()


def save(settings, slot: str, data: bytes) -> None:
    folder(settings).mkdir(parents=True, exist_ok=True)
    path_of(settings, slot).write_bytes(to_webp(data))
    _uploaded.pop(slot, None)


def reset(settings) -> None:
    for slot in SLOTS:
        path_of(settings, slot).unlink(missing_ok=True)
    _uploaded.clear()


async def _sticker(sock, ctx, slot: str):
    path = path_of(ctx.settings, slot)
    if not path.exists():
        return None
    stamp = path.stat().st_mtime
    hit = _uploaded.get(slot)
    if not hit or hit[0] != stamp:
        built = await sock.client.build_sticker_message(path.read_bytes(), passthrough=True)
        hit = _uploaded[slot] = (stamp, built)
    return await sock.client.sticker_react(ctx.chat, ctx.raw, hit[1])


async def start(sock, ctx):
    try:
        sent = await _sticker(sock, ctx, "loading")
        if sent:
            return sent
    except Exception as exc:
        logger.warn(f"[indicator] loading: {exc}")
    try:
        await ctx.react("⏳")
    except Exception:
        pass
    return None


async def finish(sock, ctx, loading, ok: bool) -> None:
    if loading:
        try:
            await sock.client.revoke_message(ctx.chat, sock.client.me.JID, loading.ID)
        except Exception as exc:
            logger.warn(f"[indicator] hapus loading: {exc}")
    try:
        if ok and await _sticker(sock, ctx, "done"):
            return
    except Exception as exc:
        logger.warn(f"[indicator] done: {exc}")
    try:
        await ctx.react("✅" if ok else "❌")
    except Exception:
        pass

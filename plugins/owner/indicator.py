from src.core.plugin import plugin
from src.wa import indicator
from src.wa.sock import unwrap_message


async def run(sock, ctx):
    if ctx.command == "resetindicator":
        indicator.reset(ctx.settings)
        await ctx.reply("Indicator reset to ⏳ / ✅")
        return
    slot = "loading" if ctx.command == "setloading" else "done"
    quoted = ctx.raw.Message.extendedTextMessage.contextInfo.quotedMessage
    inner = unwrap_message(quoted)
    if inner is None or not (inner.HasField("stickerMessage") or inner.HasField("imageMessage")):
        await ctx.reply(f"Reply an image or sticker with .{ctx.command}")
        return
    indicator.save(ctx.settings, slot, await sock.client.download_any(inner))
    await ctx.reply(f"✅ {slot} sticker saved")


PLUGIN = (
    plugin("setloading", "setdone", "resetindicator")
    .in_("owner")
    .desc("Custom sticker for loading and done")
    .prefix_only()
    .owner_only()
    .run(run)
)

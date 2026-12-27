import asyncio

from src.core.plugin import plugin
from src.wa.sock import unwrap_message


async def run(sock, ctx):
    quoted = ctx.raw.Message.extendedTextMessage.contextInfo.quotedMessage
    inner = unwrap_message(quoted)
    if inner is None or not inner.HasField("stickerMessage"):
        await ctx.reply("Reply a sticker with .sr")
        return
    data = await sock.client.download_any(inner)
    plain = bool(ctx.args) and ctx.args[0].lower() == "plain"
    sent = await sock.client.sticker_react(ctx.chat, ctx.raw, data, wrapped=not plain)
    await asyncio.sleep(5)
    await sock.client.revoke_message(ctx.chat, sock.client.me.JID, sent.ID)


PLUGIN = (
    plugin("sr")
    .in_("owner")
    .desc("Test sticker reaction as loading indicator")
    .prefix_only()
    .owner_only()
    .run(run)
)

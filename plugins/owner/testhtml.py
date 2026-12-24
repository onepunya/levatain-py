import re

from src.core.plugin import plugin
from src.wa.jid import to_jid
from src.wa.messages import msg
from src.wa.rich import detect_device
from src.wa.webui import MAX_BYTES, build_webui


async def run(sock, ctx):
    if detect_device(ctx.raw) == "ios":
        await ctx.reply("📵 This feature is only available for Android users.")
        return
    page = re.sub(r"^\S+\s*", "", ctx.body) or str((ctx.quoted or {}).get("text") or "")
    if not page.strip():
        await ctx.reply(msg("need.html") + "Example: `.testhtml <h1>Hello</h1>`")
        return
    if len(page.encode()) > MAX_BYTES:
        await ctx.reply(f"🛑 HTML too large, limit {MAX_BYTES // 1024}KB.")
        return
    try:
        await sock.client.send_message(to_jid(ctx.chat), build_webui(page, "Test HTML"))
    except Exception as exc:
        await ctx.reply(msg("fail.send", {"msg": exc}))


PLUGIN = (
    plugin("testhtml", "sendhtml")
    .in_("owner")
    .desc("Send raw HTML as a WebUI message")
    .prefix_only()
    .owner_only()
    .signal(
        "Owner asks to test raw HTML as a webui message", ["testhtml <h1>Hello</h1>"]
    )
    .run(run)
)

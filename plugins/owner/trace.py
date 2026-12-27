from src.core.plugin import plugin


async def run(sock, ctx):
    action = (ctx.args[0].lower() if ctx.args else "")
    if action == "on":
        sock.client.start_trace(ctx.chat)
    elif action == "off":
        sock.client.stop_trace()
        await ctx.reply("🔴 Stareys live log stopped")
    else:
        state = "ON" if sock.client.tracing else "OFF"
        await ctx.reply(f"Stareys live log: *{state}*\nUsage: .trace on | .trace off")


PLUGIN = (
    plugin("trace")
    .in_("owner")
    .desc("Live log of WhatsApp events (Stareys)")
    .prefix_only()
    .owner_only()
    .run(run)
)

from src.calls.device.bridge import BridgeError, bridge
from src.calls.service import service
from src.core.plugin import plugin
from src.util.logger import logger

HELP = (
    "📞 *Voice call test*\n\n"
    "• `.call pair 628xx` link the call device (bot number)\n"
    "• `.call` call, listen, answer, hang up\n"
    "• `.call your question` AI answers by phone\n"
    "• Reply a voice note with `.call`\n"
    "• `.call to 628xx your question`\n"
    "• `.call answer on|owner|off` auto answer everyone or owner only\n"
    "• `.call off` stop the call device\n"
    "• `.call help`"
)


async def run(sock, ctx):
    args = (ctx.raw_args or "").strip()
    head, _, tail = args.partition(" ")
    head = head.lower()

    async def notify(chat_id, text):
        await sock.send_message(chat_id, {"text": text})

    if head == "help":
        await ctx.reply(HELP)
        return
    if head == "off":
        service.settings = ctx.settings
        service.set_mode("off")
        service.calls.clear()
        await bridge.stop()
        await ctx.reply("📴 Call device stopped")
        return

    try:
        await service.open(ctx.settings, notify, ctx.reply)

        if head == "pair":
            phone = "".join(ch for ch in tail if ch.isdigit()) or ctx.settings.pairing_number
            if not phone:
                await ctx.reply("Use `.call pair 628xx` with the bot number")
                return
            await _pair(ctx, phone, notify)
            return

        try:
            await service.wait_ready()
        except BridgeError:
            if not bridge.need_pair:
                raise
            me = getattr(sock.client, "me", None)
            phone = ctx.settings.pairing_number or (me.JID.User if me is not None else "")
            if not phone:
                raise
            await _pair(ctx, phone, notify)
            return

        if head == "answer":
            mode = {"on": "all", "owner": "owner", "off": "off"}.get(tail.strip().lower())
            if not mode:
                await ctx.reply("Use `.call answer on|owner|off`")
                return
            if mode != "off":
                await service.greeting()
            service.set_mode(mode)
            await ctx.reply(f"📲 Auto answer: {mode}")
            return

        number = ctx.settings.owner_number
        if head == "to":
            target, _, args = tail.strip().partition(" ")
            number = "".join(ch for ch in target if ch.isdigit())
        if not number:
            await ctx.reply("Set OWNER_NUMBER or use `.call to 628xx`")
            return

        await ctx.typing()
        audio = await ctx.download("audio")
        listen = not audio and not args.strip()
        if listen:
            speech = await service.greeting()
        else:
            answer = await service.think(args.strip(), audio["buffer"] if audio else None)
            speech = await service.speech(answer)
            await ctx.reply(f"🗣️ {answer}")
        await service.dial(ctx.chat, number, speech, listen)
        await ctx.reply(f"📞 Calling +{number}...")
    except Exception as exc:
        logger.error(f"[call] {type(exc).__name__}: {exc}")
        await ctx.reply(f"❌ {exc}")


async def _pair(ctx, phone, notify):
    inner = service.on_event

    async def on_pair(event):
        name = event.get("event")
        if name == "pair_code":
            await ctx.reply(
                f"🔗 Pairing code: *{event['code']}*\nWhatsApp > Linked devices > Link with phone number"
            )
        elif name == "ready":
            bridge.handler = inner
            await ctx.reply("✅ Call device connected. Send your command again.")
        elif name == "error":
            await ctx.reply(f"❌ {event.get('message')}")
        else:
            await inner(event)

    bridge.handler = on_pair
    await bridge.send(cmd="pair", phone=phone)


PLUGIN = (
    plugin("call", "testcall", "ujicall")
    .in_("owner")
    .desc("Test AI voice call")
    .owner_only()
    .run(run)
)

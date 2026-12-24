from src.ai import memory
from src.ai.client import AINotConfigured, chat, personality
from src.core.plugin import plugin
from src.wa.messages import msg


async def run(sock, ctx):
    args = ctx.raw_args.strip() or ((ctx.quoted or {}).get("text") or "").strip()
    if not args:
        await ctx.reply(msg("need.chat"))
        return
    if args.lower().strip() in ("reset", "clear", "forget"):
        await memory.clear_history(ctx.primary_id)
        await memory.clear_user_memory(ctx.primary_id)
        await ctx.reply(msg("done.memory_reset"))
        return
    await ctx.typing()
    try:
        history = await memory.get_history(ctx.primary_id)
        user_mem = await memory.get_user_memory(ctx.primary_id)
        mem_note = ""
        if user_mem:
            mem_note = "Things remembered about the user: " + "; ".join(
                f"{k}: {v}" for k, v in list(user_mem.items())[:12]
            )
        messages = [
            {"role": item["role"], "content": item["content"]}
            for item in history[-12:]
            if item.get("role") in ("user", "assistant")
        ]
        messages.append({"role": "user", "content": args})
        response = await chat(messages, personality(mem_note))
        await memory.add_messages(
            ctx.primary_id,
            {"role": "user", "content": args},
            {"role": "assistant", "content": response},
        )
        await ctx.reply(response)
    except AINotConfigured as exc:
        await ctx.reply(str(exc))
    except Exception as exc:
        await ctx.reply(msg("fail.generic", {"msg": exc}))


PLUGIN = (
    plugin("ai", "tanya")
    .in_("ai")
    .desc("Chat with AI (with memory)")
    .prefix_only()
    .signal(
        "User explicitly asks the AI a question or wants an AI answer",
        ["ask AI who is Einstein", "ai explain photosynthesis", "chat hello"],
    )
    .run(run)
)

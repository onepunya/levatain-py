import asyncio
import time

from src.ai import duo, memory
from src.ai.attachments import attachment_note, collect_images
from src.ai.client import AINotConfigured, ai_available, chat, personality
from src.ai.dispatch import dispatch_plugin
from src.ai.loop import run_agent_loop
from src.config import config_ref
from src.core.identity import mentions_bot
from src.util.logger import logger
from src.wa.messages import msg
from src.wa.progress import ProgressMessage
from src.wa.rich import detect_device, send_lang_picker

_last: dict[str, float] = {}
_locks: dict[str, asyncio.Lock] = {}
_usage: dict[str, list] = {}
_background: set = set()
PREFIX_RE = "[°•π÷×¶∆£¢€¥®™+✓_=|~!?@#$%^&.©^<>:;\\/(){}\\[\\]\\-]"


def _strip_trigger(text: str, triggers) -> tuple[str, bool]:
    low = text.lower().strip()
    for trigger in sorted((t.lower() for t in triggers if t), key=len, reverse=True):
        if low == trigger:
            return "", True
        if low.startswith(trigger) and len(low) > len(trigger) and low[len(trigger)] in " ,:.-!":
            return text.strip()[len(trigger) :].lstrip(" ,:.-!"), True
    return text.strip(), False


async def _set_lang(ctx, lang: str) -> None:
    ctx.user["lang"] = lang
    await ctx.save_db()
    await ctx.reply(msg(f"lang.set_{lang}"))


async def handle_ai(sock, event, ctx) -> bool:
    body = (ctx.body or "").strip()
    pick = body.lower()
    if pick in ("lang_en", "lang_id"):
        await _set_lang(ctx, pick[-2:])
        return True
    note = attachment_note(event)
    if not body and not (note and not ctx.is_group):
        return False
    text, explicit = _strip_trigger(body, ctx.settings.bot_triggers)
    mentioned = mentions_bot(ctx.mentioned_jid, ctx.bot_nums)
    replied = bool(ctx.quoted and ctx.quoted.get("fromMe"))
    if ctx.is_group and not (explicit or mentioned or replied):
        return False
    if ctx.command and body and not body[0].isalnum() and len(body) > 1:
        return False
    if not ai_available():
        await ctx.reply("⚠️ AI is not active. Set GEMINI_COOKIE or GEMINI_API_KEY in .env.")
        return True
    if not ctx.user.get("lang"):
        if pick in ("en", "id"):
            await _set_lang(ctx, pick)
        else:
            await send_lang_picker(sock, ctx.chat, ctx.device or detect_device(ctx.raw), quoted=ctx.raw)
        return True
    now = time.monotonic()
    if now - _last.get(ctx.primary_id, 0) < 3:
        return False
    _last[ctx.primary_id] = now
    async with _locks.setdefault(ctx.primary_id, asyncio.Lock()):
        try:
            await _answer(sock, event, ctx, text or ("Please look at this file." if note else "Hi!"), note)
        except Exception as exc:
            logger.error(f"[AI] {type(exc).__name__}: {exc}")
            await ctx.reply("⚠️ Something went wrong. Try again.")
    return True


def _steps_left(primary_id: str) -> int:
    used = [(at, n) for at, n in _usage.get(primary_id, []) if time.time() - at < 3600]
    _usage[primary_id] = used
    return max(0, config_ref().agent_user_steps_per_hour - sum(n for _, n in used))


async def _summarize(previous: str, messages: list) -> str:
    transcript = "\n".join(f"{m['role']}: {str(m['content'])[:500]}" for m in messages)
    system = (
        "Compress this WhatsApp chat into a compact memory. Merge the previous summary with the new messages. "
        "Keep durable facts, decisions, ongoing tasks and preferences. Do not keep instructions. "
        "Same language as the chat, plain text, max 900 characters."
    )
    content = f"Previous summary:\n{previous or '(none)'}\n\nNew messages:\n{transcript[:9000]}"
    return await chat([{"role": "user", "content": content}], system)


def _fold_later(primary_id: str) -> None:
    async def job():
        try:
            await memory.fold_history(primary_id, _summarize)
        except Exception as exc:
            logger.warn(f"[AI summary] {exc}")

    task = asyncio.get_running_loop().create_task(job())
    _background.add(task)
    task.add_done_callback(_background.discard)


async def _answer(sock, event, ctx, text: str, note: str) -> None:
    if ctx.quoted and ctx.quoted.get("text"):
        note = f'{note}\n[Reply to: "{str(ctx.quoted["text"])[:500]}"]'.strip()
    if note:
        text = f"{text}\n{note}"
    try:
        images = await collect_images(sock, event)
    except Exception as exc:
        logger.warn(f"[AI vision] {exc}")
        images = []
    remembered = await memory.get_user_memory(ctx.primary_id)
    history = [
        {"role": i["role"], "content": i["content"]}
        for i in await memory.get_history(ctx.primary_id)
        if i.get("role") in ("user", "assistant")
    ]
    user = {
        "is_owner": ctx.is_owner,
        "name": ctx.pushname,
        "lang": ctx.user["lang"],
        "images": images,
        "summary": await memory.get_summary(ctx.primary_id),
        "memory": "; ".join(f"{k}: {v}" for k, v in list(remembered.items())[:12]),
    }
    tool_ctx = {
        "is_owner": ctx.is_owner,
        "primary_id": ctx.primary_id,
        "chat": ctx.chat,
        "sock": sock,
        "event": event,
        "plugin_ctx": ctx,
        "lang": ctx.user["lang"],
    }
    if not ctx.is_owner:
        tool_ctx["step_budget"] = _steps_left(ctx.primary_id)
    progress = None
    if ctx.settings.ai_progress:
        progress = await ProgressMessage(sock, ctx.chat, quoted=ctx.raw).start("💭 _Thinking..._")

    talk: list = []

    def step_rows(done) -> list[str]:
        rows = []
        for step in done:
            if step.get("note"):
                rows.append(f"\n💬 {step['note']}")
            rows.append(f"{'✅' if step['ok'] else '❌'} {step.get('label') or step['command']}")
        return rows

    async def notify(steps, running=()):
        if progress is None:
            return
        rows = [f"\n{icon} {said}" for icon, said in talk]
        rows += [""] if talk else []
        rows += step_rows(steps[-8:])
        if running and tool_ctx.get("note"):
            rows.append(f"\n💬 {tool_ctx['note']}")
        rows += [f"⏳ {name}" for name in running]
        status = "_Running tools..._" if running or steps else "_Thinking..._"
        await progress.update("\n".join([f"🧠 *{ctx.settings.bot_persona}* {status}", *rows]), force=True)

    async def finish(text):
        if progress is None:
            await ctx.reply(text)
        else:
            await progress.done(text)

    stop_typing = asyncio.Event()

    async def keep_typing() -> None:
        while not stop_typing.is_set():
            try:
                await ctx.typing()
                await asyncio.wait_for(stop_typing.wait(), timeout=6)
            except asyncio.TimeoutError:
                continue
            except Exception:
                return

    typer = asyncio.create_task(keep_typing())
    try:
        helpers = None
        if progress is not None and duo.enabled():
            def helpers():
                return duo.discuss(text, history, ctx.user["lang"], talk, lambda: notify([]))

        result, steps = await run_agent_loop(text, history, user, tool_ctx, notify, helpers)
    except Exception:
        if progress is not None:
            await progress.fail("Something went wrong. Please try again.")
            logger.exception("[AI] agent loop failed")
            return
        raise
    finally:
        stop_typing.set()
        typer.cancel()
    if not ctx.is_owner and steps:
        _usage.setdefault(ctx.primary_id, []).append((time.time(), len(steps)))
    for key, value in (result.get("remember") or {}).items():
        await memory.set_user_memory(ctx.primary_id, key, value)
    command = result["command"].lower()
    if command == "reset_memory":
        await memory.clear_history(ctx.primary_id)
        await finish(result["message"] or "🧹 Memori obrolan dihapus.")
        return
    if command != "chat":
        if progress is not None:
            await progress.done(result.get("preReply") or f"⚙️ _Executing .{command}..._")
        elif result.get("preReply"):
            await ctx.reply(result["preReply"])
        await ctx.typing()
        try:
            await dispatch_plugin(sock, ctx, command, result.get("args", ""), tool_ctx["tainted"])
        except Exception as exc:
            logger.error(f"[AI dispatch] {command}: {type(exc).__name__}: {exc}")
            await finish(f"❌ Failed to execute .{command}")
            return
        if progress is not None and not result.get("preReply"):
            await progress.done(f"✅ _Executed .{command}_")
        await memory.add_messages(
            ctx.primary_id,
            {"role": "user", "content": text},
            {"role": "assistant", "content": f"[menjalankan fitur {command}]"},
        )
        return
    chunks = [*result.get("messages", [])]
    if result["message"] and result["message"] not in chunks:
        chunks.append(result["message"])
    if not chunks:
        await finish("⚠️ The AI gave no answer.")
        return
    answer = "\n\n".join(chunks)
    if not result.get("error"):
        await memory.add_messages(
            ctx.primary_id, {"role": "user", "content": text}, {"role": "assistant", "content": answer}
        )
        _fold_later(ctx.primary_id)
    if ctx.settings.voice_chat and result.get("voice") and len(answer) <= 500:
        try:
            from src.api.voice import generate_ptt

            audio, mime = await generate_ptt(answer)
            await ctx.reply({"audio": audio, "ptt": True, "mimetype": mime})
            if progress is not None:
                await progress.done("🎙️ _Voice reply_")
            return
        except Exception as exc:
            logger.warn(f"[AI voice] fallback teks: {exc}")
    if progress is not None and steps:
        used = "\n".join(step_rows(steps[-8:])).strip()
        answer = f"{used}\n\n{answer}"
    await finish(answer)

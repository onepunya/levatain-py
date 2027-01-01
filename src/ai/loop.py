import asyncio
import json
import re
import time

from src.ai import attachments, browser, extra_tools, more_tools, selfcheck, site_deploy, user_tools
from src.ai.engine import intent
from src.ai.tools import clip, get_tool, redact, run_tool
from src.config import config_ref
from src.util.logger import logger

CONTINUE = "Next: call one more tool if needed, or answer with command=\"chat\" and the full result in \"message\" (the user cannot see tool output)."
LIMIT = "TOOL LIMIT REACHED. Do not call tools. Give the final answer now with command=\"chat\"."
TAINT = "Blocked: untrusted web/file content was read in this run, so tools that change files, run code, post data or schedule are disabled until the user sends a new message."

_DENY = r"(?:ng?gak|tidak|tak|belum|gak|ga|no|not|don't|can't|cannot)"
_TOOL = r"(?:tools?\b|sandbox_\w+|site_deploy|send_file)"
FALSE_REFUSAL = re.compile(rf"\b{_DENY}\b[^.!?\n]{{0,40}}{_TOOL}|{_TOOL}[^.!?\n]{{0,60}}\b{_DENY}\s+(?:aktif|tersedia|ada|active|available)\b", re.I)
# "aku tidak bisa menjalankan curl / mengakses endpoint itu" tanpa mencoba tool sama sekali
CANT_ACT = re.compile(
    rf"\b(?:aku|saya|gue|gw|i)\b[^.!?\n]{{0,20}}\b{_DENY}(?!\w)[^.!?\n]{{0,25}}"
    r"\b(?:menjalankan|jalankan|mengakses|akses|membuka|buka|mengecek|cek|memanggil|run|execute|access|open|call|fetch)\b"
    r"[^.!?\n]{0,40}\b(?:curl|endpoint|api|url|link|perintah|command|terminal|server|script|kode|code|file)\b",
    re.I,
)
RETRY = (
    "[SYSTEM CHECK] That answer is wrong. The tools listed under AGENT TOOLS ARE active: the bot runs them "
    "when you put them in the JSON \"command\"/\"args\" fields. They are not native functions. "
    "Do the user's last request now, replying with JSON only. If truly no listed tool fits, say so briefly."
)


def is_false_refusal(text) -> bool:
    plain = re.sub(r"[*`]", "", str(text or "")).replace("’", "'")
    return any(p.search(plain) for p in (FALSE_REFUSAL, CANT_ACT, selfcheck.CANNED, selfcheck.NO_ACCESS))


MAX_SELF_RETRY = 2


async def ask(text: str, history: list, user: dict, scratch: list) -> dict:
    """intent() yang mengecek jawabannya sendiri dan mengulang kalau salah."""
    owner = bool(user.get("is_owner"))
    extra: list = []
    for attempt in range(MAX_SELF_RETRY + 1):
        # percobaan terakhir: buang riwayat lama yang mungkin menular
        past = history[-2:] if attempt == MAX_SELF_RETRY else history
        result = await intent(text, past, user, [*scratch, *extra])
        broken = bool(result.get("error"))
        refused = not extract_calls(result, owner, 1) and is_false_refusal(selfcheck.answer_text(result))
        if not (broken or refused):
            return result
        if attempt == MAX_SELF_RETRY:
            break
        logger.warn(f"[AI] self-check: {'error' if broken else 'penolakan palsu'}, percobaan ulang {attempt + 1}")
        if broken:
            await asyncio.sleep(1.5 * (attempt + 1))
        else:
            extra = [{"role": "assistant", "content": result.get("message") or "-"}, {"role": "user", "content": RETRY}]
    # Penolakan bawaan model tidak diteruskan; jawaban jujur lain tetap dikirim apa adanya
    if not result.get("error") and selfcheck.CANNED.search(selfcheck.answer_text(result)):
        return {"command": "chat", "args": "", "message": selfcheck.GIVE_UP, "error": True}
    return result


def extract_calls(result: dict, is_owner: bool, parallel: int) -> list[dict]:
    def usable(name):
        item = get_tool(name)
        return item is not None and (is_owner or not item.owner_only)

    calls = [
        {"command": str(c["command"]), "args": str(c.get("args") or "")}
        for c in result.get("tools") or []
        if usable(c["command"])
    ][:parallel]
    if calls:
        return calls
    if usable(result.get("command")):
        return [{"command": result["command"], "args": result.get("args", "")}]
    return []


def describe(call: dict) -> str:
    name = get_tool(call["command"]).name
    lines = str(call.get("args") or "").strip().splitlines()
    target = lines[0] if lines else ""
    if name == "sandbox_run" and len(lines) > 1:
        target = f"{lines[0]}: {lines[1]}"
    target = re.sub(r"(https?://[^\s?]+)\?\S*", r"\1", redact(target))
    target = re.sub(r"[`*_~]", " ", target).strip()
    if len(target) > 60:
        target = target[:59] + "…"
    return f"--{name} {target}".strip()


MAX_FAILS = 2
RETRYABLE = {"sandbox_exec", "sandbox_run", "sandbox_write", "sandbox_read", "sandbox_list", "exec", "edit_file", "writefile"}
FALLBACKS = {
    "web_read": ("web_search", "httpget"),
    "web_search": ("web_read", "httpget"),
    "httpget": ("web_read", "web_search"),
    "image_search": ("web_search",),
    "fetch_media": ("download_url", "web_read"),
    "download_url": ("fetch_media", "web_search"),
}


def recovery_hint(name: str, failed: int, owner: bool) -> str:
    others = [n for n in FALLBACKS.get(name, ()) if (item := get_tool(n)) and (owner or not item.owner_only)]
    hint = f"\n[RECOVERY] {name} failed {failed}x."
    stop = failed >= MAX_FAILS and name not in RETRYABLE
    hint += f" Do not call {name} again in this task." if stop else " Do not repeat the same input."
    if name in RETRYABLE:
        hint += " Read the error, fix the cause, then run again."
    if others:
        hint += f" Try another tool: {', '.join(others)}."
    if name == "web_read":
        hint += " Or use web_search and read a different source; its snippets may already answer."
    return hint + " If nothing works, say honestly what failed. Never invent the result."


async def run_agent_loop(text: str, history: list, user: dict, ctx: dict, notify=None, helpers=None):
    settings = config_ref()
    owner = bool(user.get("is_owner"))
    max_steps = settings.agent_max_steps if owner else min(settings.agent_max_steps, settings.agent_max_steps_user)
    budget = (settings.agent_timeout_ms if owner else settings.agent_timeout_ms_user) / 1000
    max_steps = min(max_steps, ctx.get("step_budget", max_steps))
    deadline = time.monotonic() + budget
    scratch, steps, seen = [], [], {}
    fails: dict[str, int] = {}
    ctx["tainted"] = False
    text = selfcheck.expand_choice(text, history)
    history = [h for h in history if h.get("role") != "assistant" or not is_false_refusal(h.get("content"))]
    if helpers:
        try:
            brief = await helpers()
        except Exception as exc:
            brief = ""
            logger.warn(f"[duo] {type(exc).__name__}: {exc}")
        if brief:
            scratch.append({"role": "user", "content": f"[INTENT NOTE from a helper; if it disagrees with my message, follow my message]\n{brief}\n[/INTENT NOTE]"})
    result = await ask(text, history, user, scratch)

    first = [c["command"] for c in extract_calls(result, owner, settings.agent_max_parallel)]
    logger.info(f"[AI] tools requested: {', '.join(first) or 'none (answering directly)'}")

    while calls := extract_calls(result, owner, settings.agent_max_parallel):
        if len(steps) >= max_steps or time.monotonic() > deadline:
            scratch.append({"role": "user", "content": LIMIT})
            result = await ask(text, history, user, scratch)
            if extract_calls(result, owner, 1):
                result = {"command": "chat", "args": "", "message": "⚠️ Step limit reached, the task is not finished."}
            break
        batch = calls[: max_steps - len(steps)]

        async def run_one(call):
            item = get_tool(call["command"])
            key = f"{item.name}\n{call['args']}"
            seen[key] = seen.get(key, 0) + 1
            if seen[key] > 2:
                return call, False, "The same call was already repeated. Change approach or give the final answer."
            if item.name not in RETRYABLE and fails.get(item.name, 0) >= MAX_FAILS:
                return call, False, f"{item.name} is disabled for this task." + recovery_hint(item.name, fails[item.name], owner)
            if ctx["tainted"] and item.dangerous:
                return call, False, TAINT
            try:
                limit = max(5, deadline - time.monotonic())
                output = await asyncio.wait_for(run_tool(item.name, call["args"], ctx), limit)
                ok = True
                if item.name in ("sandbox_write", "edit_file", "writefile"):
                    seen.clear()
            except Exception as exc:
                output, ok = f"{type(exc).__name__}: {exc}", False
                logger.warn(f"[tool] {call['command']} {str(call.get('args'))[:120]} -> {output[:200]}")
                fails[item.name] = fails.get(item.name, 0) + 1
                output = clip(output) + recovery_hint(item.name, fails[item.name], owner)
            if item.untrusted:
                ctx["tainted"] = True
            return call, ok, output

        note = result.get("note") or result.get("preReply") or result.get("message")
        note = clip(redact(" ".join(str(note or "").split())), 240)
        ctx["note"] = note or f"Using {get_tool(batch[0]['command']).name} to work on this."

        async def tell(running=()):
            if notify:
                try:
                    await notify(steps, running)
                except Exception as exc:
                    logger.debug(f"[AI progress] {exc}")

        parallel = len(batch) > 1 and all(get_tool(c["command"]).parallel_safe for c in batch)
        await tell([describe(c) for c in (batch if parallel else batch[:1])])
        if len(batch) > 1 and all(get_tool(c["command"]).parallel_safe for c in batch):
            outputs = await asyncio.gather(*map(run_one, batch))
        else:
            batch = batch[:1]
            outputs = [await run_one(batch[0])]
        blocks = []
        for index, (call, ok, output) in enumerate(outputs):
            steps.append({"command": call["command"], "ok": ok, "label": describe(call), "note": "" if index else ctx["note"]})
            tag = " untrusted" if get_tool(call["command"]).untrusted else ""
            blocks.append(f"[TOOL_RESULT {call['command']} {'ok' if ok else 'error'}{tag}]\n{redact(clip(output))}\n[/TOOL_RESULT]")
        ctx["note"] = ""
        await tell()
        shown = [{"command": c["command"], "args": redact(c["args"])} for c in batch]
        scratch.append({"role": "assistant", "content": json.dumps({"command": "chat", "tools": shown}, ensure_ascii=False)})
        scratch.append({"role": "user", "content": "\n".join(blocks) + "\n" + CONTINUE})
        result = await ask(text, history, user, scratch)

    for key in ("message", "args"):
        result[key] = redact(result.get(key, ""))
    result["messages"] = [redact(m) for m in result.get("messages") or []]
    if steps and result["command"] == "chat" and not (result["message"] or result["messages"]):
        result["message"] = "Done."
    return result, steps


async def run_scheduled_task(sock, item: dict) -> str:
    user = {"is_owner": item["isOwner"], "name": "Owner", "lang": item["lang"]}
    ctx = {"is_owner": item["isOwner"], "primary_id": item["owner"], "chat": item["chat"], "sock": sock, "scheduled": True, "lang": item["lang"]}
    text = f"[SCHEDULED TASK] Nobody is chatting; do this fully on your own and put the final result in \"message\": {item['text']}"
    result, _ = await run_agent_loop(text, [], user, ctx)
    parts = [*result.get("messages", []), result["message"]]
    return "\n\n".join(p for p in parts if p) or "Finished without a text result."

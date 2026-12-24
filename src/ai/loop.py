import asyncio
import json
import re
import time

from src.ai import attachments, browser, extra_tools, more_tools, site_deploy, user_tools  # noqa: F401  (registrasi tool)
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
RETRY = (
    "[SYSTEM CHECK] That answer is wrong. The tools listed under AGENT TOOLS ARE active: the bot runs them "
    "when you put them in the JSON \"command\"/\"args\" fields. They are not native functions. "
    "Do the owner's last request now, replying with JSON only."
)


def is_false_refusal(text) -> bool:
    return bool(FALSE_REFUSAL.search(re.sub(r"[*`]", "", str(text or ""))))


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
    """Label satu baris untuk progres: --tool target."""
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


async def run_agent_loop(text: str, history: list, user: dict, ctx: dict, notify=None, helpers=None):
    settings = config_ref()
    owner = bool(user.get("is_owner"))
    max_steps = settings.agent_max_steps if owner else min(settings.agent_max_steps, settings.agent_max_steps_user)
    budget = (settings.agent_timeout_ms if owner else settings.agent_timeout_ms_user) / 1000
    max_steps = min(max_steps, ctx.get("step_budget", max_steps))
    deadline = time.monotonic() + budget
    scratch, steps, seen = [], [], {}
    ctx["tainted"] = False
    if owner:
        # Penolakan palsu lama di riwayat bikin model mengulanginya terus.
        history = [h for h in history if h.get("role") != "assistant" or not is_false_refusal(h.get("content"))]
    # Duo jalan bareng panggilan utama supaya tidak menambah waktu tunggu.
    helper = asyncio.create_task(helpers()) if helpers else None
    try:
        result = await intent(text, history, user, scratch)
    except BaseException:
        if helper:
            helper.cancel()
        raise
    if owner and not extract_calls(result, owner, 1) and is_false_refusal(result.get("message")):
        logger.warn("[AI] model claimed it has no tools, asking again")
        scratch.append({"role": "assistant", "content": result["message"]})
        scratch.append({"role": "user", "content": RETRY})
        result = await intent(text, history, user, scratch)

    # Dua agent ngobrol di semua percakapan; catatannya hanya dipakai saat ada tool.
    brief = ""
    if helper:
        try:
            brief = await helper
        except Exception as exc:
            logger.warn(f"[duo] {type(exc).__name__}: {exc}")
    if brief and extract_calls(result, owner, 1):
        scratch.append({"role": "user", "content": f"[HELPER ANALYSIS, notes only]\n{brief}\n[/HELPER ANALYSIS]"})

    first = [c["command"] for c in extract_calls(result, owner, settings.agent_max_parallel)]
    logger.info(f"[AI] tools requested: {', '.join(first) or 'none (answering directly)'}")

    while calls := extract_calls(result, owner, settings.agent_max_parallel):
        if len(steps) >= max_steps or time.monotonic() > deadline:
            scratch.append({"role": "user", "content": LIMIT})
            result = await intent(text, history, user, scratch)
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
            if ctx["tainted"] and item.dangerous:
                return call, False, TAINT
            try:
                limit = max(5, deadline - time.monotonic())
                output = await asyncio.wait_for(run_tool(item.name, call["args"], ctx), limit)
                ok = True
            except Exception as exc:
                output, ok = f"{type(exc).__name__}: {exc}", False
            if item.untrusted:
                ctx["tainted"] = True
            return call, ok, output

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
        for call, ok, output in outputs:
            steps.append({"command": call["command"], "ok": ok, "label": describe(call)})
            tag = " untrusted" if get_tool(call["command"]).untrusted else ""
            blocks.append(f"[TOOL_RESULT {call['command']} {'ok' if ok else 'error'}{tag}]\n{redact(clip(output))}\n[/TOOL_RESULT]")
        await tell()
        shown = [{"command": c["command"], "args": redact(c["args"])} for c in batch]
        scratch.append({"role": "assistant", "content": json.dumps({"command": "chat", "tools": shown}, ensure_ascii=False)})
        scratch.append({"role": "user", "content": "\n".join(blocks) + "\n" + CONTINUE})
        result = await intent(text, history, user, scratch)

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

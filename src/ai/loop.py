import asyncio
import json
import time

from src.ai import attachments, browser, extra_tools, site_deploy, user_tools  # noqa: F401  (registrasi tool)
from src.ai.engine import intent
from src.ai.tools import clip, get_tool, redact, run_tool
from src.config import config_ref
from src.util.logger import logger

CONTINUE = "Next: call one more tool if needed, or answer with command=\"chat\" and the full result in \"message\" (the user cannot see tool output)."
LIMIT = "TOOL LIMIT REACHED. Do not call tools. Give the final answer now with command=\"chat\"."
TAINT = "Blocked: untrusted web/file content was read in this run, so tools that change files, run code, post data or schedule are disabled until the user sends a new message."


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


async def run_agent_loop(text: str, history: list, user: dict, ctx: dict, notify=None):
    settings = config_ref()
    owner = bool(user.get("is_owner"))
    max_steps = settings.agent_max_steps if owner else min(settings.agent_max_steps, settings.agent_max_steps_user)
    budget = (settings.agent_timeout_ms if owner else settings.agent_timeout_ms_user) / 1000
    max_steps = min(max_steps, ctx.get("step_budget", max_steps))
    deadline = time.monotonic() + budget
    scratch, steps, seen = [], [], {}
    ctx["tainted"] = False
    result = await intent(text, history, user, scratch)

    while calls := extract_calls(result, owner, settings.agent_max_parallel):
        if len(steps) >= max_steps or time.monotonic() > deadline:
            scratch.append({"role": "user", "content": LIMIT})
            result = await intent(text, history, user, scratch)
            if extract_calls(result, owner, 1):
                result = {"command": "chat", "args": "", "message": "⚠️ Batas langkah tercapai, tugas belum selesai."}
            break
        batch = calls[: max_steps - len(steps)]

        async def run_one(call):
            item = get_tool(call["command"])
            key = f"{item.name}\n{call['args']}"
            seen[key] = seen.get(key, 0) + 1
            if seen[key] > 2:
                return call, False, "Panggilan yang sama sudah diulang. Ganti pendekatan atau jawab final."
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

        if len(batch) > 1 and all(get_tool(c["command"]).parallel_safe for c in batch):
            outputs = await asyncio.gather(*map(run_one, batch))
        else:
            batch = batch[:1]
            outputs = [await run_one(batch[0])]
        blocks = []
        for call, ok, output in outputs:
            steps.append({"command": call["command"], "ok": ok})
            tag = " untrusted" if get_tool(call["command"]).untrusted else ""
            blocks.append(f"[TOOL_RESULT {call['command']} {'ok' if ok else 'error'}{tag}]\n{redact(clip(output))}\n[/TOOL_RESULT]")
        if notify:
            try:
                await notify(steps)
            except Exception as exc:
                logger.debug(f"[AI progress] {exc}")
        shown = [{"command": c["command"], "args": redact(c["args"])} for c in batch]
        scratch.append({"role": "assistant", "content": json.dumps({"command": "chat", "tools": shown}, ensure_ascii=False)})
        scratch.append({"role": "user", "content": "\n".join(blocks) + "\n" + CONTINUE})
        result = await intent(text, history, user, scratch)

    for key in ("message", "args"):
        result[key] = redact(result.get(key, ""))
    result["messages"] = [redact(m) for m in result.get("messages") or []]
    if steps and result["command"] == "chat" and not (result["message"] or result["messages"]):
        result["message"] = "Selesai."
    return result, steps


async def run_scheduled_task(sock, item: dict) -> str:
    user = {"is_owner": item["isOwner"], "name": "Owner", "lang": item["lang"]}
    ctx = {"is_owner": item["isOwner"], "primary_id": item["owner"], "chat": item["chat"], "sock": sock, "scheduled": True, "lang": item["lang"]}
    text = f"[SCHEDULED TASK] Nobody is chatting; do this fully on your own and put the final result in \"message\": {item['text']}"
    result, _ = await run_agent_loop(text, [], user, ctx)
    parts = [*result.get("messages", []), result["message"]]
    return "\n\n".join(p for p in parts if p) or "Selesai tanpa hasil teks."

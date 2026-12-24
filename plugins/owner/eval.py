import asyncio
import os
import re
import signal
from pathlib import Path

from src.core.plugin import plugin
from src.wa.progress import ProgressMessage
from src.util.utils import get_args, truncate
from src.wa.messages import msg

WORKSPACE_ROOT = Path.cwd().resolve()
_session_cwd: dict[str, Path] = {}
BLOCKLIST = (
    re.compile(r"rm\s+-rf\s+/(?!\S)"),
    re.compile(r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:"),
    re.compile(r"\bmkfs\b"),
    re.compile(r"\bdd\s+if="),
    re.compile(r">\s*/dev/(sd|nvme|hd)"),
    re.compile(r"\b(shutdown|reboot|poweroff)\b"),
    re.compile(r"\bchmod\s+-R\s+777\s+/"),
    re.compile(r"\bchown\s+-R\s+\S+\s+/"),
)


def _cwd(key: str) -> Path:
    return _session_cwd.get(key, WORKSPACE_ROOT)


def _inside(base: Path, target: str) -> Path | None:
    try:
        resolved = (base / target).resolve()
    except Exception:
        return None
    if resolved != WORKSPACE_ROOT and WORKSPACE_ROOT not in resolved.parents:
        return None
    return resolved


def _display(path: Path) -> str:
    text = str(path)
    root = str(WORKSPACE_ROOT)
    return "~" + text[len(root) :] if text.startswith(root) else text


async def run(sock, ctx):
    raw_cmd = get_args(ctx.body).strip()
    if not raw_cmd:
        await ctx.reply(
            f"💻 *Workspace Terminal*\nCwd: `{_display(_cwd(ctx.chat))}`\n\n"
            "Example: `.exec ls`, `.exec cd folder`, `.exec curl https://...`"
        )
        return
    if any(pattern.search(raw_cmd) for pattern in BLOCKLIST):
        await ctx.reply(msg("fail.destructive", {"cmd": raw_cmd}))
        return
    cwd = _cwd(ctx.chat)
    if re.match(r"^cd(\s|$)", raw_cmd):
        target = re.sub(r"^cd\s*", "", raw_cmd).strip() or str(WORKSPACE_ROOT)
        nxt = _inside(cwd, target)
        if nxt is None:
            await ctx.reply(msg("fail.workspace_escape"))
            return
        if not nxt.exists() or not nxt.is_dir():
            await ctx.reply(msg("fail.folder_missing", {"path": target}))
            return
        _session_cwd[ctx.chat] = nxt
        await ctx.reply(f"📁 Cwd: `{_display(nxt)}`")
        return
    bar = ProgressMessage(sock, ctx.chat, quoted=ctx.raw)
    await bar.start(f"💻 Running: `{raw_cmd}`")

    async def spin():
        while True:
            await asyncio.sleep(1.5)
            await bar.stage(f"💻Running: `{raw_cmd}`")

    spinner = asyncio.create_task(spin())
    out, failed = "", False
    try:
        proc = await asyncio.create_subprocess_shell(
            raw_cmd,
            cwd=str(cwd),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            start_new_session=True,
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)
            stdout = stdout.decode(errors="replace")
            stderr = stderr.decode(errors="replace")
            failed = proc.returncode != 0
            if failed:
                out = truncate(stdout + (stderr or f"exit code {proc.returncode}"))
            else:
                out = (
                    truncate(stdout.strip())
                    or truncate(stderr.strip())
                    or "(no output)"
                )
        except asyncio.TimeoutError:
            os.killpg(proc.pid, signal.SIGKILL)
            await proc.wait()
            out, failed = "timeout 30s", True
    except Exception as exc:
        out, failed = str(exc), True
    finally:
        spinner.cancel()
    if failed:
        await bar.fail(f"`{raw_cmd}`\n```{out}```")
    else:
        await bar.done(f"✅\n```{out}```")


PLUGIN = (
    plugin("exec", "sh", "term")
    .in_("owner")
    .desc(
        "Run shell commands (ls, cd, cat, curl, etc.) in the bot workspace. Owner only."
    )
    .prefix_only()
    .owner_only()
    .signal(
        "Owner asks to run/test shell commands, curl APIs, ls/cd/cat files, or anything that needs shell access",
        [
            "run this curl: curl https://api.example.com",
            "try ls workspace",
            "cd folder-test then ls",
            "cat file.json in workspace",
        ],
    )
    .run(run)
)

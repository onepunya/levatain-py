"""Shortcut owner: `$ <shell>` dan `>> <python>` (padanan runOwnerShell di handler.js)."""
from __future__ import annotations

import asyncio
import ast
import inspect
import pprint
import textwrap


async def _run_shell(command: str) -> str:
    proc = await asyncio.create_subprocess_shell(
        command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    stdout, stderr = await proc.communicate()
    out, err = stdout.decode(errors="replace"), stderr.decode(errors="replace")
    if proc.returncode:
        return f"Command failed: {command}\n{err}"
    return out or err or "Done."


async def _run_python(code: str, scope: dict):
    """Ekspresi langsung dikembalikan; blok statement pakai `return` sendiri."""
    env = dict(scope)
    try:
        ast.parse(code, mode="eval")
        body = f"return (\n{code}\n)"
    except SyntaxError:
        body = code
    source = "async def __owner_eval__():\n" + textwrap.indent(body, "    ")
    exec(compile(source, "<eval>", "exec"), env)
    result = await env["__owner_eval__"]()
    if inspect.isawaitable(result):
        result = await result
    return result


async def run_owner_shell(sock, chat, body: str, scope: dict) -> bool:
    if body.startswith("$ "):
        try:
            text = await _run_shell(body[2:])
        except Exception as exc:
            text = str(exc)
    elif body.startswith(">> "):
        try:
            result = await _run_python(body[3:], scope)
            text = result if isinstance(result, str) else pprint.pformat(result)
        except Exception as exc:
            text = f"{type(exc).__name__}: {exc}"
    else:
        return False
    await sock.send_message(chat, {"text": text})
    return True

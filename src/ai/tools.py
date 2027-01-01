import ast
import asyncio
import json
import os
import re
import shlex
import shutil
import signal
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from src.ai import web
from src.config import config_ref

SECRET_KEY = re.compile(r"KEY|TOKEN|SECRET|COOKIE|PASS|PWD|AUTH|DEVICE_ID|SHUMEI|HIF", re.I)
PROTECTED = {"session", ".git", ".levatain", ".cache", "database", "logs"}
SKIP_DIRS = {"node_modules", ".git", "session", ".sandbox", "database", "__pycache__", "logs", ".venv", "venv"}
BLOCKLIST = [re.compile(p) for p in (
    r"rm\s+-rf\s+/(?!\S)", r"rm\s+-rf\s+(\.|\*|~)(\s|$)", r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;",
    r"\bmkfs\b", r"\bdd\s+if=", r">\s*/dev/(sd|nvme|hd)", r"\b(shutdown|reboot|poweroff)\b",
    r"\b(chmod|chown)\s+-R\s+\S+\s+/(?!\S)", r"\|\s*(sudo\s+)?(ba|z)?sh\b",
)]


@dataclass
class Tool:
    name: str
    description: str
    run: Callable
    aliases: tuple = ()
    owner_only: bool = True
    parallel_safe: bool = False
    untrusted: bool = False
    dangerous: bool = False


REGISTRY: dict[str, Tool] = {}
TOOLS: list[Tool] = []


def tool(name: str, description: str, **flags):
    def wrap(fn):
        item = Tool(name, description, fn, **flags)
        TOOLS.append(item)
        for key in (name, *item.aliases):
            REGISTRY[key] = item
        return fn

    return wrap


def get_tool(name: str) -> Tool | None:
    return REGISTRY.get(str(name or "").lower())


def tools_prompt(is_owner: bool) -> str:
    return "\n".join(
        f"- {t.name}: {t.description}{' [read-only: may be batched in \"tools\"]' if t.parallel_safe else ''}"
        for t in TOOLS
        if is_owner or not t.owner_only
    )


async def run_tool(name: str, args: str, ctx: dict) -> str:
    item = get_tool(name)
    if item is None:
        raise ValueError(f"Unknown tool: {name}")
    if item.owner_only and not ctx.get("is_owner"):
        raise PermissionError("This tool is owner only.")
    return await item.run(str(args or ""), ctx)


def redact(text: str) -> str:
    out = str(text or "")
    for key, value in os.environ.items():
        if len(value) >= 8 and SECRET_KEY.search(key):
            out = out.replace(value, f"[REDACTED:{key}]")
    return out


def clip(text: str, limit: int = 12000) -> str:
    text = str(text or "")
    return text if len(text) <= limit else f"{text[:limit]}\n… (dipotong, {len(text) - limit} karakter)"


def root() -> Path:
    return Path(config_ref().base_dir).resolve()


def sandbox_root(ctx: dict | None = None) -> Path:
    base = root() / ".sandbox"
    if ctx is not None and not ctx.get("is_owner"):
        base = base / "users" / re.sub(r"\W+", "_", ctx.get("primary_id") or "anon")
    base.mkdir(parents=True, exist_ok=True)
    return base


def inside(base: Path, target: str) -> Path:
    path = (base / (str(target or "").strip() or ".")).resolve()
    if path != base and base not in path.parents:
        raise ValueError("Path is outside the allowed folder.")
    return path


def is_secret(path: Path) -> bool:
    name = path.name
    if re.fullmatch(r"\.env(\..+)?", name) and name != ".env.example":
        return True
    if name in (".aisong-session.json", "session.db") or "gemini" in name and name.endswith(".json"):
        return True
    try:
        parts = path.relative_to(root()).parts
    except ValueError:
        return True
    return bool(parts) and parts[0] in PROTECTED


def project_path(target: str, must_exist: bool = False) -> Path:
    if not str(target or "").strip():
        raise ValueError("Path is required.")
    path = inside(root(), target)
    if is_secret(path):
        raise PermissionError("File rahasia/terlindungi.")
    if must_exist and not path.is_file():
        raise FileNotFoundError(f"File not found: {target}")
    return path


def split_first(args: str) -> tuple[str, str]:
    head, _, rest = str(args).partition("\n")
    return head.strip(), rest


@tool("readfile", "Read a project text file. args: path [start-end]", aliases=("read_file",), parallel_safe=True)
async def readfile(args, ctx):
    parts = args.split()
    path = project_path(parts[0] if parts else "", must_exist=True)
    if path.stat().st_size > 400_000:
        raise ValueError("File terlalu besar.")
    text = path.read_text(encoding="utf-8", errors="replace")
    match = re.fullmatch(r"(\d+)-(\d+)", parts[1]) if len(parts) > 1 else None
    if match:
        text = "\n".join(text.split("\n")[max(0, int(match[1]) - 1) : int(match[2])])
    return f"📄 {path.relative_to(root())}\n{clip(text)}"


@tool("search_in_files", "Search text/regex in project source. Line 1 pattern, line 2 optional scope, line 3 optional extension", aliases=("grep",), parallel_safe=True)
async def search_in_files(args, ctx):
    lines = [line.strip() for line in args.split("\n") if line.strip()]
    if not lines:
        raise ValueError("Pattern is required.")
    try:
        pattern = re.compile(lines[0], re.I)
    except re.error:
        pattern = re.compile(re.escape(lines[0]), re.I)
    scope = inside(root(), lines[1] if len(lines) > 1 else ".")
    extension = lines[2].lstrip("*") if len(lines) > 2 else ""

    def scan():
        hits = []
        files = [scope] if scope.is_file() else (
            Path(folder) / name
            for folder, dirs, names in os.walk(scope)
            if not dirs.__setitem__(slice(None), [d for d in dirs if d not in SKIP_DIRS])
            for name in names
        )
        for path in files:
            if path.is_symlink() or is_secret(path) or not str(path).endswith(extension):
                continue
            try:
                if path.stat().st_size > 1_000_000:
                    continue
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            for number, line in enumerate(text.split("\n"), 1):
                if pattern.search(line):
                    hits.append(f"{path.relative_to(root())}:{number}: {line.strip()[:200]}")
                    if len(hits) >= 80:
                        return hits
        return hits

    hits = await asyncio.to_thread(scan)
    return "\n".join(hits) or "Nothing matched."


@tool("listdir", "List a project folder. args: optional path", aliases=("list_dir",), parallel_safe=True)
async def listdir(args, ctx):
    path = inside(root(), args.strip() or ".")
    return "\n".join(sorted(f"{p.name}{'/' if p.is_dir() else ''}" for p in path.iterdir())) or "(empty)"


@tool("writefile", "Create or overwrite a project file. Line 1 path, then content", aliases=("write_file",), dangerous=True)
async def writefile(args, ctx):
    name, content = split_first(args)
    path = project_path(name)
    check_python(path, content)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return f"✅ Ditulis {path.relative_to(root())} ({len(content)} karakter)"


def check_python(path: Path, content: str) -> None:
    if path.suffix == ".py":
        try:
            ast.parse(content)
        except SyntaxError as exc:
            raise ValueError(f"Syntax error on line {exc.lineno}: {exc.msg}. File not changed.")


EDIT_BLOCK = re.compile(r"^<{3,}[ \t]*SEARCH[ \t]*\n(.*?)\n={3,}[ \t]*\n(.*?)(?:\n)?^>{3,}[ \t]*REPLACE[ \t]*$", re.M | re.S)


@tool("edit_file", "Patch a file. Line 1 path, then blocks '<<<<<<< SEARCH / old / ======= / new / >>>>>>> REPLACE'", aliases=("editfile", "patch_file"), dangerous=True)
async def edit_file(args, ctx):
    name, content = split_first(args)
    path = project_path(name, must_exist=True)
    blocks = EDIT_BLOCK.findall(content.replace("\r\n", "\n"))
    if not blocks:
        raise ValueError("No SEARCH/REPLACE block.")
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    for index, (old, new) in enumerate(blocks, 1):
        count = text.count(old) if old.strip() else 0
        if count != 1:
            raise ValueError(f"Block {index}: SEARCH matched {count} times (must be 1). Nothing was changed.")
        text = text.replace(old, new, 1)
    check_python(path, text)
    path.write_text(text, encoding="utf-8")
    return f"✅ Diedit {path.relative_to(root())} ({len(blocks)} blok)"


@tool("deletefile", "Delete a project file or folder", aliases=("delete_file",), dangerous=True)
async def deletefile(args, ctx):
    path = project_path(args.strip())
    if path == root():
        raise ValueError("Cannot delete the root.")
    if path.is_dir():
        if any(is_secret(p) for p in path.rglob("*")):
            raise PermissionError("Folder berisi file terlindungi.")
        shutil.rmtree(path)
    else:
        path.unlink()
    return f"🗑️ Dihapus {args.strip()}"


async def shell(command: str, cwd: Path, env: dict | None, timeout: int = 60) -> str:
    if not command.strip():
        raise ValueError("Command is required.")
    if any(rule.search(command) for rule in BLOCKLIST):
        raise PermissionError("Command blocked.")
    process = await asyncio.create_subprocess_shell(
        command, cwd=cwd, env=env, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, start_new_session=True
    )
    output = bytearray()

    async def drain():
        while chunk := await process.stdout.read(65536):
            output.extend(chunk)
            del output[:-200_000]
        await process.wait()

    try:
        await asyncio.wait_for(drain(), timeout)
    except (asyncio.TimeoutError, asyncio.CancelledError) as exc:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        if isinstance(exc, asyncio.CancelledError):
            raise
        raise TimeoutError(f"Command exceeded {timeout} seconds.")
    text = clip(output.decode(errors="replace").strip() or "(tanpa output)")
    if process.returncode:
        raise RuntimeError(f"exit {process.returncode}\n{text}")
    return text


def clean_env() -> dict:
    base = str(sandbox_root())
    path = f"{Path(sys.executable).parent}:{os.environ.get('PATH', '/usr/bin:/bin')}"
    return {"PATH": path, "HOME": base, "TMPDIR": base, "LANG": "C.UTF-8"}


@tool("exec", "PROJECT shell command on the real bot folder (git, pip, python)", aliases=("sh", "term"), dangerous=True)
async def exec_project(args, ctx):
    return await shell(args, root(), None, 30)


@tool("sandbox_exec", "ISOLATED cwd shell command in .sandbox with stripped env", aliases=("sb_exec",), dangerous=True)
async def sandbox_exec(args, ctx):
    return await shell(args, sandbox_root(), clean_env())


@tool("sandbox_run", "Run code in .sandbox. Line 1: python|bash|node, rest: code", aliases=("run_code",), dangerous=True)
async def sandbox_run(args, ctx):
    language, code = split_first(args)
    runner = {"python": ("python3", ".py"), "py": ("python3", ".py"), "bash": ("bash", ".sh"), "node": ("node", ".js")}.get(language.lower())
    if not runner or not code.strip():
        raise ValueError("Baris 1 = python|bash|node, sisanya kode.")
    name = f"run_{os.urandom(6).hex()}{runner[1]}"
    (sandbox_root() / name).write_text(code, encoding="utf-8")
    return await shell(f"{runner[0]} {name}", sandbox_root(), clean_env(), 30)


@tool("sandbox_write", "Write a file in .sandbox. Line 1 path, then content", aliases=("sb_write",), dangerous=True)
async def sandbox_write(args, ctx):
    name, content = split_first(args)
    path = inside(sandbox_root(), name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return f"✅ .sandbox/{name} ({len(content)} karakter)"


@tool("sandbox_read", "Read a file from .sandbox", aliases=("sb_read",), parallel_safe=True)
async def sandbox_read(args, ctx):
    return clip(inside(sandbox_root(), args).read_text(encoding="utf-8", errors="replace"))


@tool("sandbox_list", "List files in .sandbox", aliases=("sb_list",), parallel_safe=True)
async def sandbox_list(args, ctx):
    path = inside(sandbox_root(), args)
    return "\n".join(sorted(p.name + ("/" if p.is_dir() else "") for p in path.iterdir())) or "(empty)"


@tool("sandbox_clear", "Delete everything in .sandbox", aliases=("sb_clear",), dangerous=True)
async def sandbox_clear(args, ctx):
    shutil.rmtree(sandbox_root())
    sandbox_root()
    return "🧹 Sandbox dikosongkan."


def format_response(result: dict) -> str:
    text = web.decode(result)
    if "html" in result["type"]:
        page = web.parse_page(text, result["url"])
        text = f"{page['title']}\n\n{page['text']}"
    elif "json" in result["type"]:
        try:
            text = json.dumps(json.loads(text), indent=2, ensure_ascii=False)
        except ValueError:
            pass
    return f"HTTP {result['status']} {result['url']}\n{clip(text)}"


def url_from_curl(args: str) -> str:
    """Terima URL polos atau perintah `curl` GET yang ditempel apa adanya."""
    text = args.strip()
    if not text.lower().startswith("curl "):
        return text
    tokens = shlex.split(text.replace("\\\n", " "))
    if any(t in ("-d", "--data", "--data-raw", "-F", "-H", "--header", "POST", "PUT", "DELETE") for t in tokens):
        raise ValueError("This curl needs headers or a body: use http_post instead.")
    for token in tokens[1:]:
        if token.startswith(("http://", "https://")):
            return token
    raise ValueError("No URL found in the curl command.")


@tool("httpget", "HTTP GET for APIs and status checks. args: url (or a pasted curl GET command)", aliases=("fetch", "http_get", "curl"), parallel_safe=True, untrusted=True)
async def httpget(args, ctx):
    return format_response(await web.safe_fetch(url_from_curl(args)))


@tool("http_post", "HTTP POST. Line 1 URL, optional 'Header: value' lines, blank line, body", aliases=("post",), dangerous=True, untrusted=True)
async def http_post(args, ctx):
    lines = args.replace("\r", "").split("\n")
    url = lines.pop(0).strip()
    headers = {}
    while lines and (match := re.match(r"([A-Za-z][\w-]*):\s*(.*)$", lines[0])):
        headers[match[1].lower()] = match[2]
        lines.pop(0)
    body = "\n".join(lines).strip()
    if body and "content-type" not in headers:
        headers["content-type"] = "application/json" if body[:1] in "{[" else "text/plain"
    return format_response(await web.safe_fetch(url, "POST", headers, body.encode()))

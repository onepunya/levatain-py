"""Tool agen tambahan, hanya pustaka standar."""
import base64
import hashlib
import json
import platform
import re
import secrets
import shutil
import socket
import uuid
from datetime import date

from src.ai.tools import SKIP_DIRS, clean_env, inside, is_secret, project_path, root, shell, split_first, tool

SAFE = {"owner_only": False, "parallel_safe": True}


@tool("json_format", "Validate and pretty-print JSON. args: json", **SAFE)
async def json_format(args, ctx):
    return json.dumps(json.loads(args), indent=2, ensure_ascii=False)


@tool("base64_tool", "Base64. Line 1: encode|decode, rest: text", **SAFE)
async def base64_tool(args, ctx):
    mode, text = split_first(args)
    if mode.strip() == "decode":
        return base64.b64decode(text.strip()).decode("utf-8", "replace")
    return base64.b64encode(text.encode()).decode()


@tool("hash_text", "Hash text. Line 1: md5|sha1|sha256|sha512, rest: text", **SAFE)
async def hash_text(args, ctx):
    algo, text = split_first(args)
    if algo.strip() not in ("md5", "sha1", "sha256", "sha512"):
        raise ValueError("Algoritma: md5, sha1, sha256, sha512.")
    return hashlib.new(algo.strip(), text.encode()).hexdigest()


@tool("uuid_gen", "Generate a random UUID v4", owner_only=False)
async def uuid_gen(args, ctx):
    return str(uuid.uuid4())


@tool("password_gen", "Generate a strong random password. args: optional length 8-64", owner_only=False)
async def password_gen(args, ctx):
    size = min(64, max(8, int(args.strip() or 16)))
    return secrets.token_urlsafe(64)[:size]


@tool("text_stats", "Count characters, words and lines. args: text", **SAFE)
async def text_stats(args, ctx):
    return f"karakter={len(args)} kata={len(args.split())} baris={len(args.splitlines())}"


@tool("date_diff", "Days between two dates. args: YYYY-MM-DD YYYY-MM-DD", **SAFE)
async def date_diff(args, ctx):
    a, b = (date.fromisoformat(x) for x in args.split()[:2])
    return f"{(b - a).days} hari"


@tool("dns_lookup", "Resolve a domain to IP addresses. args: domain", parallel_safe=True)
async def dns_lookup(args, ctx):
    return "\n".join(sorted({row[4][0] for row in socket.getaddrinfo(args.strip(), None)}))


@tool("system_info", "Server OS, Python version and disk space", parallel_safe=True)
async def system_info(args, ctx):
    disk = shutil.disk_usage(root())
    return f"{platform.platform()}\nPython {platform.python_version()}\ndisk bebas {disk.free // 2**20} MB"


@tool("tree", "Project folder tree (3 levels). args: optional folder", parallel_safe=True)
async def tree(args, ctx):
    base, out = inside(root(), args), []

    def walk(folder, depth):
        for item in sorted(folder.iterdir()):
            if len(out) >= 200 or item.name in SKIP_DIRS or item.is_symlink() or is_secret(item):
                continue
            out.append("  " * depth + item.name + ("/" if item.is_dir() else ""))
            if item.is_dir() and depth < 2:
                walk(item, depth + 1)

    walk(base, 0)
    return "\n".join(out) or "(kosong)"


@tool("file_info", "Size, line count and sha256 of a project file. args: path", parallel_safe=True)
async def file_info(args, ctx):
    data = project_path(args.strip(), must_exist=True).read_bytes()
    return f"{len(data)} byte, {len(data.splitlines())} baris\nsha256 {hashlib.sha256(data).hexdigest()}"


@tool("py_check", "Check Python syntax of a project file. args: path", parallel_safe=True)
async def py_check(args, ctx):
    path = project_path(args.strip(), must_exist=True)
    compile(path.read_bytes(), path.name, "exec")
    return "Sintaks OK"


@tool("git_status", "git status and last 5 commits of the bot folder", parallel_safe=True)
async def git_status(args, ctx):
    return await shell("git status --short --branch && git log --oneline -5", root(), clean_env())


@tool("regex_test", "Find regex matches. Line 1: pattern, rest: text", parallel_safe=True)
async def regex_test(args, ctx):
    pattern, text = split_first(args)
    return json.dumps(re.findall(pattern.strip(), text[:5000])[:50], ensure_ascii=False)

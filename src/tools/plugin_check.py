import asyncio
import importlib.util
import re
from pathlib import Path

import httpx

from src.core.loader import collect_plugins

ROOT = Path(__file__).resolve().parents[2]
URL = re.compile(r"https?://([a-z0-9][a-z0-9.-]*\.[a-z]{2,})", re.I)
IGNORED = {"chat.whatsapp.com", "wa.me", "www.w3.org", "bit.ly", "youtu.be", "vt.tiktok.com", "github.com"}


def check_imports(only: str = "") -> tuple[int, list[str]]:
    total, failed = 0, []
    for path in sorted((ROOT / "plugins").rglob("*.py")):
        name = path.relative_to(ROOT).as_posix()
        if path.name.startswith("_") or only not in name.lower():
            continue
        total += 1
        try:
            spec = importlib.util.spec_from_file_location(f"levatain_check_{path.parent.name}_{path.stem}", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            if not collect_plugins(module):
                raise ValueError("tidak ada PLUGIN yang valid")
        except Exception as exc:
            failed.append(f"❌ {name}: {type(exc).__name__}: {str(exc)[:150]}")
    return total, failed


def find_hosts(only: str = "") -> dict[str, set[str]]:
    hosts: dict[str, set[str]] = {}
    for folder in ("plugins", "src/api"):
        for path in (ROOT / folder).rglob("*.py"):
            name = path.relative_to(ROOT).as_posix()
            if only and only not in name.lower():
                continue
            for host in URL.findall(path.read_text(encoding="utf-8", errors="replace")):
                if host.lower() not in IGNORED:
                    hosts.setdefault(host.lower(), set()).add(name)
    return hosts


async def probe(hosts: dict[str, set[str]]) -> list[str]:
    gate = asyncio.Semaphore(8)

    async def one(client, host, files):
        async with gate:
            try:
                status = (await client.get(f"https://{host}/")).status_code
            except Exception as exc:
                return f"🔴 {host} mati ({type(exc).__name__}) ← {', '.join(sorted(files))}"
        if status >= 500:
            return f"🔴 {host} HTTP {status} ← {', '.join(sorted(files))}"
        if status in (401, 403, 429):
            return f"🟡 {host} dibatasi (HTTP {status})"
        return None

    async with httpx.AsyncClient(timeout=8, follow_redirects=True) as client:
        results = await asyncio.gather(*(one(client, h, f) for h, f in sorted(hosts.items())))
    return [line for line in results if line]


async def check_plugins(only: str = "", with_probe: bool = True) -> tuple[str, bool]:
    total, failed = check_imports(only)
    lines = [f"🧩 Import: {total - len(failed)}/{total} file OK", *failed]
    dead = False
    if with_probe:
        hosts = find_hosts(only)
        problems = await probe(hosts)
        dead = any(line.startswith("🔴") for line in problems)
        lines.append(f"🌐 Host API dicek: {len(hosts)}, bermasalah: {len(problems)}")
        lines += problems
    return "\n".join(lines), bool(failed) or dead

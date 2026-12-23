"""Spesialis kode: tugas dilempar ke OpenCode CLI (`opencode run`), jawabannya teks saja."""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import signal
import subprocess
import tarfile
import tempfile
import time
import urllib.request

from src.ai.tools import clean_env, clip, is_secret, project_path, root, sandbox_root, tool
from src.util.logger import logger

ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
NO_TOOLS = json.dumps({"permission": {"*": "deny"}})
RULES = (
    "You are a coding specialist. Do not use any tools. Reply with text only: "
    "the complete code or patch plus a short explanation. State any assumption.\n\n"
)


# Daftar model gratis Zen sering berubah: cek `opencode models`, ganti lewat OPENCODE_MODEL.
DEFAULT_MODELS = "opencode/deepseek-v4.1-flash-free,opencode/hy4-flash-free,opencode/subq-savant-1.4-free"
PER_MODEL, TOTAL, COOLDOWN = 90, 240, 600
_cooldown: dict[str, float] = {}


RELEASE = "https://opencode.ai/update/api/latest/cli/opencode/opencode-linux-{arch}.tar.gz"
_install: asyncio.Task | None = None


MIN_RAM_MB, MIN_DISK_MB = 512, 600  # perkiraan, ubah RAM lewat OPENCODE_MIN_RAM_MB


def free_ram_mb() -> int | None:
    """Sisa RAM menurut limit container (cgroup); None bila tidak terbaca."""
    for limit_file, used_file in (
        ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory.current"),
        ("/sys/fs/cgroup/memory/memory.limit_in_bytes", "/sys/fs/cgroup/memory/memory.usage_in_bytes"),
    ):
        try:
            with open(limit_file) as a, open(used_file) as b:
                limit, used = int(a.read()), int(b.read())
        except (OSError, ValueError):  # "max" = tanpa limit
            continue
        if limit < 1 << 50:
            return max(0, limit - used) >> 20
    try:
        with open("/proc/meminfo") as info:
            return next(int(x.split()[1]) >> 10 for x in info if x.startswith("MemAvailable:"))
    except (OSError, StopIteration, ValueError):
        return None


def check_ram() -> None:
    need = int(os.environ.get("OPENCODE_MIN_RAM_MB") or MIN_RAM_MB)
    free = free_ram_mb()
    if free is not None and free < need:
        raise MemoryError(f"RAM tidak cukup: sisa {free} MB, butuh {need} MB. Dibatalkan.")


class Progress:
    """Pembungkus respons unduhan: log tiap 10% dan batal bila RAM menipis."""

    def __init__(self, response):
        self.response = response
        self.total = int(response.headers.get("Content-Length") or 0)
        self.done = self.shown = 0

    def read(self, size=-1):
        chunk = self.response.read(size)
        self.done += len(chunk)
        step = self.done * 10 // self.total if self.total else self.done // (20 << 20)
        if step > self.shown:
            self.shown = step
            free = free_ram_mb()
            percent = f"{min(step * 10, 100)}% " if self.total else ""
            logger.info(f"[coder] mengunduh {percent}({self.done >> 20} MB, sisa RAM {free} MB)")
            if free is not None and free < 100:
                raise MemoryError(f"RAM tinggal {free} MB, unduhan dibatalkan.")
        return chunk


def preflight(folder) -> None:
    check_ram()
    disk = shutil.disk_usage(folder).free >> 20
    if disk < MIN_DISK_MB:
        raise OSError(f"Disk tidak cukup: sisa {disk} MB, butuh {MIN_DISK_MB} MB. Dibatalkan.")
    logger.info(f"[coder] cek OK: sisa RAM {free_ram_mb()} MB, disk {disk} MB")


def download_binary(target) -> str:
    """Unduh build resmi, ambil file `opencode` saja, tes jalan baru dipasang."""
    arm = os.uname().machine in ("aarch64", "arm64")
    preflight(target.parent)
    errors = []
    for arch in ("arm64",) if arm else ("x64", "x64-baseline"):
        part = target.with_name("opencode.part")
        try:
            logger.info(f"[coder] mengunduh OpenCode {arch}...")
            request = urllib.request.Request(RELEASE.format(arch=arch), headers={"User-Agent": "curl/8"})
            with urllib.request.urlopen(request, timeout=60) as response:
                with tarfile.open(fileobj=Progress(response), mode="r|gz") as archive:
                    for member in archive:
                        if member.isfile() and os.path.basename(member.name) == "opencode":
                            with part.open("wb") as output:
                                shutil.copyfileobj(archive.extractfile(member), output, 1 << 20)
                            break
                    else:
                        raise RuntimeError("arsip tidak berisi file opencode")
            part.chmod(0o755)
            subprocess.run([str(part), "--version"], check=True, capture_output=True, timeout=30)
            part.replace(target)
            logger.info(f"[coder] OpenCode terpasang di {target}")
            return str(target)
        except MemoryError:
            raise
        except Exception as exc:
            errors.append(f"{arch}: {type(exc).__name__}: {exc}")
            logger.warn(f"[coder] unduh gagal {errors[-1]}")
        finally:
            part.unlink(missing_ok=True)
    raise RuntimeError("Gagal memasang OpenCode. " + " | ".join(errors))


async def ensure_binary() -> str:
    global _install
    target = root() / "opencode"
    for found in (os.environ.get("OPENCODE_BIN"), str(target), shutil.which("opencode")):
        if found and os.path.isfile(found) and os.access(found, os.X_OK):
            return found
    if _install is None or _install.done():
        _install = asyncio.create_task(asyncio.to_thread(download_binary, target))
    # shield: unduhan tetap lanjut walau batas waktu agent habis
    return await asyncio.shield(_install)


async def preinstall() -> None:
    """Dipanggil saat bot start; gagal cukup dicatat, bot tetap jalan."""
    try:
        logger.info(f"[coder] OpenCode siap: {await ensure_binary()}")
    except Exception as exc:
        logger.warn(f"[coder] OpenCode tidak dipasang: {exc}")


def model_chain() -> list[str]:
    raw = os.environ.get("OPENCODE_MODEL") or DEFAULT_MODELS
    models = [m.strip() for m in raw.split(",") if m.strip()]
    ready = [m for m in models if _cooldown.get(m, 0) <= time.monotonic()]
    return ready or models  # semua sedang jeda: tetap coba


def build_brief(args: str) -> str:
    """Baris 'file: path' diganti isi file project (file rahasia ditolak)."""
    out = []
    for line in args.strip().splitlines():
        if not line.lower().startswith("file:"):
            out.append(line)
            continue
        path = project_path(line[5:].strip(), must_exist=True)
        if is_secret(path):
            raise PermissionError(f"File rahasia tidak boleh dikirim: {path.name}")
        body = path.read_text(encoding="utf-8", errors="replace")
        out.append(f"<file path=\"{line[5:].strip()}\">\n{clip(body, 30000)}\n</file>")
    return "\n".join(out)


@tool(
    "delegate_code",
    "Ask the OpenCode coding specialist to write or fix code. It cannot see the chat: give a full brief. "
    "Line 1 short goal, then requirements and errors; a line 'file: path' attaches that project file. "
    "It only returns text; save and test the result with other tools",
    aliases=("code_agent",),
    dangerous=True,
)
async def delegate_code(args, ctx):
    if not args.strip():
        raise ValueError("Brief kosong.")
    brief = RULES + build_brief(args)
    binary = await ensure_binary()
    check_ram()
    deadline = time.monotonic() + TOTAL
    errors = []
    for model in model_chain():
        left = deadline - time.monotonic()
        if left < 10:
            break
        try:
            text = await run_model(binary, model, brief, min(PER_MODEL, left))
        except Exception as exc:
            reason = f"{type(exc).__name__}: {str(exc)[-200:]}"
            logger.warn(f"[coder] {model} gagal, coba berikutnya. {reason}")
            _cooldown[model] = time.monotonic() + COOLDOWN
            errors.append(f"{model}: {reason}")
            continue
        _cooldown.pop(model, None)
        logger.info(f"[coder] dijawab {model}")
        return clip(f"[model: {model}]\n{text}")
    raise RuntimeError("Semua model kode gagal.\n" + "\n".join(errors))


async def run_model(binary: str, model: str, brief: str, timeout: float) -> str:
    command = [binary, "run", "--model", model, brief]

    with tempfile.TemporaryDirectory(dir=sandbox_root()) as work:
        env = clean_env() | {"OPENCODE_CONFIG_CONTENT": NO_TOOLS, "NO_COLOR": "1"}
        if os.environ.get("OPENCODE_API_KEY"):
            env["OPENCODE_API_KEY"] = os.environ["OPENCODE_API_KEY"]
        process = await asyncio.create_subprocess_exec(
            *command, cwd=work, env=env, start_new_session=True,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        try:
            out, err = await asyncio.wait_for(process.communicate(), timeout)
        finally:
            if process.returncode is None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
    text = ANSI.sub("", out.decode(errors="replace")).strip()
    if process.returncode or not text:
        detail = ANSI.sub("", err.decode(errors="replace")).strip()[-800:]
        raise RuntimeError(f"OpenCode gagal (exit {process.returncode}): {detail or text or 'tanpa output'}")
    return text

import asyncio
import re
import shutil
import tempfile
import time
from pathlib import Path

from src.api.iplookup import start_ip_watcher
from src.config import config_ref
from src.util.logger import logger

CLEAN_EVERY = 10 * 60
TEMP_PATTERN = re.compile(r"^(vn|fx)-\d+-|^levatain-")
_tasks: list[asyncio.Task] = []


def clean_temp_files(max_age: int = 600) -> int:
    removed = 0
    now = time.time()
    for path in Path(tempfile.gettempdir()).iterdir():
        if not TEMP_PATTERN.match(path.name):
            continue
        try:
            if now - path.lstat().st_mtime <= max_age:
                continue
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink()
            removed += 1
        except OSError:
            pass
    return removed


async def _every(seconds: int, job) -> None:
    while True:
        try:
            await job()
        except Exception as exc:
            logger.warn(f"[background] {exc}")
        await asyncio.sleep(seconds)


async def _clean() -> None:
    await asyncio.to_thread(clean_temp_files)


def start_background_jobs() -> None:
    if _tasks:
        return
    loop = asyncio.get_running_loop()
    _tasks.append(loop.create_task(_every(CLEAN_EVERY, _clean)))
    _tasks.append(loop.create_task(start_ip_watcher(config_ref().dashboard_port)))

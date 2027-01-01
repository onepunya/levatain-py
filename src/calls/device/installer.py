import asyncio
import hashlib
import json
import os
import platform
import shutil
import subprocess
import tarfile
import urllib.request
from pathlib import Path

SOURCE = "src/calls/device"
INDEX = "https://go.dev/dl/?mode=json"
FILES = "https://go.dev/dl/"
ARCHES = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}
lock = asyncio.Lock()


def binary_path(base_dir: Path) -> Path:
    return Path(os.environ.get("CALLBRIDGE_BIN") or base_dir / SOURCE / "callbridge")


def _stamp(base_dir: Path) -> str:
    digest = hashlib.sha256()
    for name in ("main.go", "build.sh"):
        digest.update((base_dir / SOURCE / name).read_bytes())
    return digest.hexdigest()


def _is_current(base_dir: Path) -> bool:
    if os.environ.get("CALLBRIDGE_BIN"):
        return True
    stamp = base_dir / SOURCE / ".stamp"
    return binary_path(base_dir).is_file() and stamp.is_file() and stamp.read_text() == _stamp(base_dir)


def _download_go(work: Path) -> Path:
    go = work / "go/bin/go"
    marker = work / "go/.complete"
    if marker.is_file():
        return go
    arch = ARCHES.get(platform.machine().lower())
    if platform.system() != "Linux" or not arch:
        raise RuntimeError(f"auto build is not supported on {platform.system()} {platform.machine()}")
    with urllib.request.urlopen(INDEX, timeout=60) as response:
        releases = json.load(response)
    found = next(
        item
        for release in releases
        if release.get("stable")
        for item in release["files"]
        if item["os"] == "linux" and item["arch"] == arch and item["kind"] == "archive"
    )
    archive = work / found["filename"]
    digest = hashlib.sha256()
    with urllib.request.urlopen(FILES + found["filename"], timeout=120) as response, open(archive, "wb") as out:
        while chunk := response.read(1 << 20):
            digest.update(chunk)
            out.write(chunk)
    if digest.hexdigest() != found["sha256"]:
        archive.unlink(missing_ok=True)
        raise RuntimeError("Go download checksum mismatch")
    shutil.rmtree(work / "go", ignore_errors=True)
    with tarfile.open(archive) as bundle:
        bundle.extractall(work, filter="data")
    archive.unlink()
    marker.touch()
    return go


def _build(base_dir: Path) -> None:
    work = base_dir / ".levatain/gotool"
    for name in ("path", "cache", "tmp"):
        (work / name).mkdir(parents=True, exist_ok=True)
    go = _download_go(work)
    env = {
        **os.environ,
        "PATH": f"{go.parent}{os.pathsep}{os.environ.get('PATH', '')}",
        "GOROOT": str(go.parent.parent),
        "GOPATH": str(work / "path"),
        "GOCACHE": str(work / "cache"),
        "GOTMPDIR": str(work / "tmp"),
        "GOTOOLCHAIN": "auto",
        "GOFLAGS": "-p=1 -modcacherw",
        "GOOS": "linux",
        "GOARCH": ARCHES[platform.machine().lower()],
    }
    log_path = base_dir / "logs/callbridge-build.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "wb") as log:
        result = subprocess.run(
            ["sh", str(base_dir / SOURCE / "build.sh")],
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            timeout=1800,
        )
    if result.returncode:
        tail = log_path.read_text(errors="replace")[-900:]
        raise RuntimeError(f"callbridge build failed:\n{tail}")
    (base_dir / SOURCE / ".stamp").write_text(_stamp(base_dir))


async def ensure(base_dir: Path, progress=None) -> None:
    if _is_current(base_dir):
        return
    if lock.locked() and progress:
        await progress("⏳ The call device is still being built, please wait...")
    async with lock:
        if _is_current(base_dir):
            return
        if progress:
            await progress("🛠️ Building the call device. This takes a few minutes...")
        await asyncio.to_thread(_build, base_dir)

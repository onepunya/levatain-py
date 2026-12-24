"""Source tree sync to GitHub (used by owner pushgh; shared helper)."""
from __future__ import annotations

import base64
from pathlib import Path

import httpx

from src.config import config_ref
from src.util.logger import logger

ROOT = Path(__file__).resolve().parents[2]
FOLDERS = ("plugins", "src", "tests", "assets")
ROOT_FILES = ("index.py", "magic.py", "requirements.txt", "README.md", ".env.example", ".gitignore", "LICENSE")
SUFFIXES = {".py", ".html", ".md", ".txt", ".css", ".js", ".json"}


def is_enabled() -> bool:
    s = config_ref()
    return bool((s.github_sync_token or s.github_token) and (s.github_sync_repo or s.github_repo))


def source_files() -> list[Path]:
    files = [ROOT / name for name in ROOT_FILES if (ROOT / name).is_file()]
    for folder in FOLDERS:
        base = ROOT / folder
        if not base.exists():
            continue
        files += [
            path
            for path in base.rglob("*")
            if path.is_file()
            and (folder == "assets" or path.suffix in SUFFIXES)
            and not path.is_symlink()
            and "__pycache__" not in path.parts
        ]
    return sorted(set(files))


async def push_source(message: str = "chore: sync source") -> tuple[int, str]:
    s = config_ref()
    token = s.github_sync_token or s.github_token
    repo = s.github_sync_repo or s.github_repo
    branch = s.github_sync_branch or "main"
    if not token or not repo:
        raise RuntimeError("GITHUB_SYNC_TOKEN/GITHUB_TOKEN and GITHUB_SYNC_REPO are not set")
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "levatain-py",
    }
    base = f"https://api.github.com/repos/{repo}/git"
    async with httpx.AsyncClient(timeout=90, headers=headers) as client:

        async def call(method, url, **kwargs):
            response = await client.request(method, url, **kwargs)
            if response.status_code >= 300:
                detail = ""
                try:
                    detail = response.json().get("message", "")
                except Exception:
                    detail = response.text[:120]
                raise RuntimeError(f"GitHub {response.status_code}: {detail}")
            return response.json()

        head = (await call("GET", f"{base}/ref/heads/{branch}"))["object"]["sha"]
        tree = []
        for path in source_files():
            content = base64.b64encode(path.read_bytes()).decode()
            blob = await call("POST", f"{base}/blobs", json={"content": content, "encoding": "base64"})
            tree.append(
                {
                    "path": path.relative_to(ROOT).as_posix(),
                    "mode": "100644",
                    "type": "blob",
                    "sha": blob["sha"],
                }
            )
        new_tree = await call("POST", f"{base}/trees", json={"tree": tree})
        commit = await call(
            "POST",
            f"{base}/commits",
            json={"message": message, "tree": new_tree["sha"], "parents": [head]},
        )
        await call("PATCH", f"{base}/refs/heads/{branch}", json={"sha": commit["sha"]})
    url = f"https://github.com/{repo}/commit/{commit['sha']}"
    logger.success(f"[GitHubSync] Pushed {len(tree)} files → {url}")
    return len(tree), url

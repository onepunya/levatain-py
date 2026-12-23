import re
import shutil
import subprocess
import threading

from src.config import config_ref
from src.runtime.state import set_tunnel_url
from src.util.logger import logger

URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com", re.I)
_process = None


def _find_binary():
    found = shutil.which("cloudflared")
    if found:
        return found
    settings = config_ref()
    for candidate in (
        settings.base_dir / ".bin" / "cloudflared",
        settings.base_dir / "cloudflared",
    ):
        if candidate.is_file():
            try:
                candidate.chmod(0o755)
            except Exception:
                pass
            return str(candidate)
    return None


def _pump(process) -> None:
    try:
        for raw in process.stderr:
            line = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
            match = URL_RE.search(line)
            if match:
                set_tunnel_url(match.group(0))
                logger.success(f"Tunnel aktif: {match.group(0)}")
    except Exception:
        pass


def start_tunnel(port: int) -> None:
    global _process
    settings = config_ref()
    if not settings.tunnel_enabled:
        return
    if not settings.dashboard_password:
        logger.warn("CLOUDFLARE_TUNNEL dilewati: DASHBOARD_PASSWORD belum diatur.")
        return
    binary = _find_binary()
    if not binary:
        logger.warn(
            "CLOUDFLARE_TUNNEL aktif tapi cloudflared tidak ditemukan. "
            "Install cloudflared atau taruh binary di folder project."
        )
        return
    try:
        _process = subprocess.Popen(
            [binary, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        threading.Thread(target=_pump, args=(_process,), daemon=True, name="tunnel").start()
        logger.info("Memulai Cloudflare tunnel...")
    except Exception as exc:
        logger.error(f"[tunnel] gagal start: {exc}")


def stop_tunnel() -> None:
    global _process
    if _process is not None:
        try:
            _process.terminate()
        except Exception:
            pass
        _process = None
    set_tunnel_url(None)

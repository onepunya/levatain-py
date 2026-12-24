import base64
import hmac
import json
import os
import platform
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from src.config import config_ref
from src.core.loader import plugins
from src.runtime.state import get_state
from src.storage.db import get_db
from src.util.logger import logger, recent_commands, recent_logs

CLIENT_DIR = Path(__file__).resolve().parent / "dashboard-client"
MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
}
_server = None


def _mask_number(value) -> str:
    digits = "".join(ch for ch in str(value or "") if ch.isdigit())
    if len(digits) > 4:
        return "•" * min(8, len(digits) - 4) + digits[-4:]
    return "(hidden)"


def _format_uptime(seconds: float) -> str:
    total = int(seconds)
    days = total // 86400
    hours = (total % 86400) // 3600
    minutes = (total % 3600) // 60
    secs = total % 60
    parts = []
    if days:
        parts.append(f"{days}h")
    if hours or days:
        parts.append(f"{hours}j")
    parts.append(f"{minutes:02d}m")
    parts.append(f"{secs:02d}d")
    return " ".join(parts)


def _local_ips() -> list[str]:
    ips = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if ip not in ips:
                ips.append(ip)
    except Exception:
        pass
    return ips


def _plugin_breakdown() -> dict:
    counts: dict[str, int] = {}
    seen = set()
    for item in plugins.values():
        key = id(item.run)
        if key in seen:
            continue
        seen.add(key)
        tag = ((item.meta or {}).get("interface") or {}).get("tag") or "lainnya"
        counts[tag] = counts.get(tag, 0) + 1
    return counts


def get_status() -> dict:
    settings = config_ref()
    state = get_state()
    bot = state.get("bot")
    db = get_db() or {"users": {}, "groups": {}}
    users = db.get("users") or {}
    top_users = [
        {"id": _mask_number(uid), "name": user.get("name") or "User", "hit": int(user.get("hit") or 0)}
        for uid, user in users.items()
        if int(user.get("hit") or 0) > 0
    ]
    top_users.sort(key=lambda item: item["hit"], reverse=True)
    started = getattr(bot, "started_at", None) or time.time()
    try:
        import resource

        rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    except Exception:
        rss_mb = 0
    mem_total = 0
    mem_free = 0
    try:
        with open("/proc/meminfo", encoding="utf-8") as handle:
            info = {}
            for line in handle:
                if ":" in line:
                    key, value = line.split(":", 1)
                    info[key] = int(value.strip().split()[0]) // 1024
            mem_total = info.get("MemTotal", 0)
            mem_free = info.get("MemAvailable", 0)
    except Exception:
        pass
    try:
        loadavg = os.getloadavg()
    except Exception:
        loadavg = (0.0, 0.0, 0.0)
    server_state = state.get("sock")
    connected = bool(state.get("connected"))
    return {
        "botName": settings.bot_name,
        "connected": connected,
        "uptime": _format_uptime(max(0, time.time() - started)),
        "plugins": len(plugins),
        "pluginBreakdown": _plugin_breakdown(),
        "owner": _mask_number(settings.owner_number) if settings.owner_number else "(not set)",
        "memory": f"{rss_mb:.1f}",
        "memTotalMB": mem_total,
        "memFreeMB": mem_free,
        "memPct": f"{((mem_total - mem_free) / mem_total * 100) if mem_total else 0:.1f}",
        "totalUsers": len(users),
        "totalGroups": len(db.get("groups") or {}),
        "totalCommands": sum(int(user.get("hit") or 0) for user in users.values()),
        "topUsers": top_users[:5],
        "recentCommands": list(recent_commands)[:10],
        "recentLogs": list(recent_logs)[:15],
        "server": {
            "hostname": socket.gethostname(),
            "localIps": _local_ips(),
            "publicIp": "-",
            "tunnelUrl": state.get("tunnel_url") or "-",
            "city": "",
            "country": "",
            "isp": "",
            "platform": f"{platform.system().lower()} {platform.release()}",
            "arch": platform.machine(),
            "nodeVer": f"Python {sys.version.split()[0]}",
            "pid": os.getpid(),
            "cpuModel": platform.processor() or "-",
            "cpuCores": os.cpu_count() or 0,
            "loadavg": [f"{value:.2f}" for value in loadavg],
        },
    }


def _is_local(handler) -> bool:
    address = str(handler.client_address[0] if handler.client_address else "")
    return address in ("127.0.0.1", "::1", "::ffff:127.0.0.1")


def _is_authorized(handler) -> bool:
    settings = config_ref()
    password = settings.dashboard_password
    if not password:
        return _is_local(handler)
    header = str(handler.headers.get("Authorization") or "")
    if not header.lower().startswith("basic "):
        return False
    try:
        supplied = base64.b64decode(header.split(" ", 1)[1].strip()).decode("utf-8", errors="replace")
    except Exception:
        return False
    expected = f"{settings.dashboard_user}:{password}"
    return hmac.compare_digest(supplied.encode(), expected.encode())


class DashboardHandler(BaseHTTPRequestHandler):
    server_version = "LevatainDashboard/1.0"

    def log_message(self, fmt, *args) -> None:
        return None

    def _send(self, status: int, body: bytes, content_type: str, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def do_GET(self) -> None:
        if not _is_authorized(self):
            headers = {}
            if config_ref().dashboard_password:
                headers["WWW-Authenticate"] = 'Basic realm="Levatain Dashboard", charset="UTF-8"'
            message = (
                b"Authentication required"
                if config_ref().dashboard_password
                else b"Dashboard hanya tersedia dari localhost. Atur DASHBOARD_PASSWORD untuk akses jarak jauh."
            )
            self._send(401, message, "text/plain; charset=utf-8", headers)
            return
        try:
            pathname = unquote(urlparse(self.path).path)
        except Exception:
            self._send(400, b"Bad request", "text/plain; charset=utf-8")
            return
        if pathname == "/api/status":
            body = json.dumps(get_status(), ensure_ascii=False, default=str).encode("utf-8")
            self._send(200, body, "application/json; charset=utf-8")
            return
        if pathname.startswith("/dashboard-client/"):
            relative = pathname[len("/dashboard-client/"):]
            target = (CLIENT_DIR / relative).resolve()
            if CLIENT_DIR.resolve() in target.parents and target.is_file() and target.name != "index.html":
                self._send(
                    200,
                    target.read_bytes(),
                    MIME.get(target.suffix.lower(), "application/octet-stream"),
                )
                return
        index = CLIENT_DIR / "index.html"
        if not index.exists():
            self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        persona = config_ref().bot_persona.replace("<", "").replace(">", "").replace("&", "").replace('"', "").replace("'", "")
        html = index.read_text(encoding="utf-8").replace("{{persona}}", persona)
        self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")


def start_dashboard(port: int | None = None):
    global _server
    if _server is not None:
        return _server
    settings = config_ref()
    port = port or settings.dashboard_port
    if settings.dashboard_public and not settings.dashboard_password:
        logger.warn("DASHBOARD_PUBLIC ignored: DASHBOARD_PASSWORD is not set.")
    host = "0.0.0.0" if settings.dashboard_password and settings.dashboard_public else "127.0.0.1"
    try:
        _server = ThreadingHTTPServer((host, port), DashboardHandler)
    except OSError as exc:
        logger.error(f"Dashboard failed to listen on {host}:{port}: {exc}")
        _server = None
        return None
    _server.daemon_threads = True
    thread = threading.Thread(target=_server.serve_forever, name="dashboard", daemon=True)
    thread.start()
    auth = " (Basic Auth aktif)" if settings.dashboard_password else " (localhost-only)"
    logger.success(f"Dashboard listen {host}:{port}{auth}")
    try:
        from src.dashboard.tunnel import start_tunnel

        start_tunnel(port)
    except Exception as exc:
        logger.warn(f"[dashboard] tunnel: {exc}")
    return _server


def stop_dashboard() -> None:
    global _server
    if _server is not None:
        try:
            _server.shutdown()
            _server.server_close()
        except Exception:
            pass
        _server = None

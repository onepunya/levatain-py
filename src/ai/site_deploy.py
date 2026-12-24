import asyncio
import functools
import re
import shutil
import subprocess
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from src.ai.tools import sandbox_root, tool
from src.config import config_ref
from src.dashboard.tunnel import URL_RE, _find_binary

SITES: dict[str, dict] = {}


class StaticHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def list_directory(self, path):
        self.send_error(404)

    def send_head(self):
        base = Path(self.directory).resolve()
        target = Path(self.translate_path(self.path)).resolve()
        hidden = any(part.startswith(".") for part in self.path.split("?")[0].split("/") if part)
        if hidden or (target != base and base not in target.parents):
            self.send_error(404)
            return None
        return super().send_head()


def stop_site(name: str) -> bool:
    site = SITES.pop(name, None)
    if not site:
        return False
    site["timer"].cancel()
    site["process"].terminate()
    site["server"].shutdown()
    site["server"].server_close()
    return True


def _wait_url(process) -> str | None:
    found: list[str] = []
    ready = threading.Event()

    def pump():
        for line in process.stderr:
            match = URL_RE.search(line)
            if match and not found:
                found.append(match[0])
                ready.set()
        ready.set()

    threading.Thread(target=pump, daemon=True).start()
    ready.wait(40)
    return found[0] if found else None


@tool("site_deploy", "Publish a static site from .sandbox/sites/<name>/ (needs index.html) to a temporary public URL. args: name [ttl=minutes]", aliases=("deploy_site",), dangerous=True)
async def site_deploy(args, ctx):
    tokens = args.lower().split()
    name = next((t for t in tokens if not t.startswith("ttl=")), "")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,30}", name):
        raise ValueError("Nama situs: huruf kecil, angka, strip.")
    folder = sandbox_root() / "sites" / name
    if not (folder / "index.html").is_file():
        raise ValueError(f".sandbox/sites/{name}/index.html does not exist yet")
    if name in SITES:
        return f"🌐 Already online: {SITES[name]['url']}"
    settings = config_ref()
    if len(SITES) >= settings.site_max:
        raise ValueError(f"Maximum of {settings.site_max} active sites.")
    binary = _find_binary() or shutil.which("cloudflared")
    if not binary:
        raise RuntimeError("cloudflared not found. Put the binary at .bin/cloudflared.")
    ttl = next((int(t[4:]) for t in tokens if re.fullmatch(r"ttl=\d+", t)), settings.site_ttl_min)
    ttl = min(max(ttl, 1), 360)
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(StaticHandler, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    process = subprocess.Popen(
        [binary, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{server.server_port}"],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
    )
    url = await asyncio.to_thread(_wait_url, process)
    if not url:
        process.terminate()
        server.shutdown()
        server.server_close()
        raise RuntimeError("Tunnel was not ready within 40 seconds.")
    timer = asyncio.get_running_loop().call_later(ttl * 60, stop_site, name)
    SITES[name] = {"url": url, "process": process, "server": server, "timer": timer, "until": time.time() + ttl * 60}
    return f"🌐 {name} online: {url}\nTurns off automatically in {ttl} minutes."


@tool("site_list", "List running test sites", parallel_safe=True)
async def site_list(args, ctx):
    return "\n".join(f"• {n} → {s['url']} ({max(0, int((s['until'] - time.time()) / 60))} minutes)" for n, s in SITES.items()) or "No sites are online."


@tool("site_stop", "Stop a test site. args: name | all", dangerous=True)
async def site_stop(args, ctx):
    name = args.strip().lower()
    if name == "all":
        return f"✅ {sum(stop_site(n) for n in list(SITES))} situs dihentikan."
    return "✅ Dihentikan." if stop_site(name) else "Site not found."

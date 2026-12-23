
"""Public IP lookup helpers (port of MD src/api/iplookup.js)."""
from __future__ import annotations

import socket
import time

import httpx

from src.util.logger import logger

_cache = {"publicIp": None, "isp": None, "city": None, "country": None, "fetchedAt": 0}
CACHE_TTL = 10 * 60


def get_local_ips() -> list[dict]:
    result = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            addr = info[4][0]
            if not addr.startswith("127."):
                result.append({"name": hostname, "address": addr})
    except Exception:
        pass
    return result


def get_hostname() -> str:
    try:
        return socket.gethostname()
    except Exception:
        return "unknown"


async def lookup_public_ip(force: bool = False) -> dict:
    global _cache
    if not force and _cache.get("publicIp") and time.time() - (_cache.get("fetchedAt") or 0) < CACHE_TTL:
        return _cache
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get("http://ip-api.com/json/?fields=status,message,country,city,isp,query")
            data = r.json()
            if data.get("status") == "success":
                _cache = {
                    "publicIp": data.get("query"),
                    "isp": data.get("isp"),
                    "city": data.get("city"),
                    "country": data.get("country"),
                    "fetchedAt": time.time(),
                }
                return _cache
    except Exception:
        pass
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get("https://api.ipify.org?format=json")
            data = r.json()
            if data.get("ip"):
                _cache = {"publicIp": data["ip"], "isp": None, "city": None, "country": None, "fetchedAt": time.time()}
                return _cache
    except Exception:
        pass
    logger.warn("Failed to auto-detect public IP")
    return _cache


def get_cached_ip_info() -> dict:
    return _cache

async def start_ip_watcher(port: int, interval: float = CACHE_TTL) -> None:
    """Log public/local endpoint information initially and periodically."""
    async def announce(force: bool = True):
        info = await lookup_public_ip(force=force)
        local = get_local_ips()
        host = get_hostname()
        local_str = ", ".join(f"{item['address']}:{port}" for item in local) or f"127.0.0.1:{port}"
        if info.get("publicIp"):
            geo = ", ".join(x for x in (info.get("city"), info.get("country")) if x)
            suffix = f" ({geo}{' — ' + info['isp'] if info.get('isp') else ''})" if geo else ""
            logger.success(f"🌐 Publik: {info['publicIp']}:{port}{suffix}")
        logger.info(f"🖥️ Host: {host} | Lokal: {local_str}")
    await announce(True)
    while True:
        await __import__('asyncio').sleep(interval)
        await announce(True)

# JavaScript-style compatibility names for modules ported from MD.
getLocalIps = get_local_ips
getHostname = get_hostname
lookupPublicIp = lookup_public_ip
getCachedIpInfo = get_cached_ip_info
startIpWatcher = start_ip_watcher

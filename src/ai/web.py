import asyncio
import ipaddress
import re
import socket
from urllib.parse import parse_qs, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"


async def assert_public_url(url: str) -> str:
    parsed = urlparse(str(url or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Hanya URL http/https yang diizinkan.")
    if parsed.username or parsed.password:
        raise ValueError("URL berisi kredensial ditolak.")
    host = parsed.hostname.lower()
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("Alamat lokal diblokir.")
    try:
        records = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise ValueError(f"Host tidak ditemukan: {host}")
    for record in records:
        if not ipaddress.ip_address(record[4][0].split("%")[0]).is_global:
            raise ValueError("Alamat jaringan privat diblokir.")
    return parsed.geturl()


async def safe_fetch(url: str, method: str = "GET", headers: dict | None = None, body=None, max_bytes: int = 1_500_000) -> dict:
    headers = {"user-agent": UA, **(headers or {})}
    async with httpx.AsyncClient(timeout=20, follow_redirects=False) as client:
        for _ in range(5):
            url = await assert_public_url(url)
            async with client.stream(method, url, headers=headers, content=body) as response:
                if response.is_redirect and response.headers.get("location"):
                    target = urljoin(url, response.headers["location"])
                    if urlparse(target).netloc != urlparse(url).netloc:
                        headers = {k: v for k, v in headers.items() if k.lower() not in ("authorization", "cookie")}
                    url = target
                    if response.status_code in (301, 302, 303):
                        method, body = "GET", None
                    continue
                data = bytearray()
                truncated = False
                async for chunk in response.aiter_bytes():
                    data.extend(chunk)
                    if len(data) > max_bytes:
                        del data[max_bytes:]
                        truncated = True
                        break
                return {
                    "url": url,
                    "status": response.status_code,
                    "type": response.headers.get("content-type", ""),
                    "data": bytes(data),
                    "truncated": truncated,
                }
    raise ValueError("Terlalu banyak redirect.")


def decode(result: dict) -> str:
    match = re.search(r"charset=([\w-]+)", result["type"])
    try:
        return result["data"].decode(match[1] if match else "utf-8", errors="replace")
    except LookupError:
        return result["data"].decode("utf-8", errors="replace")


def parse_page(html: str, base: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else ""
    links = []
    for node in soup.select("a[href]")[:80]:
        links.append(f"- {node.get_text(' ', strip=True)[:80] or '(no text)'} → {urljoin(base, node['href'])}")
    media = list(dict.fromkeys(
        urljoin(base, node.get("src"))
        for node in soup.select("img[src], video[src], audio[src], source[src]")
    ))[:60]
    for node in soup(["script", "style", "noscript", "nav", "footer", "svg"]):
        node.decompose()
    text = re.sub(r"\n\s*\n+", "\n\n", soup.get_text("\n", strip=True))
    return {"title": title, "text": text, "links": links, "media": media}


async def web_search(query: str) -> list[dict]:
    async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers={"user-agent": UA}) as client:
        response = await client.post("https://html.duckduckgo.com/html/", data={"q": query})
        results = []
        for node in BeautifulSoup(response.text, "html.parser").select(".result"):
            link = node.select_one("a.result__a")
            if not link:
                continue
            href = link.get("href", "")
            href = parse_qs(urlparse(href).query).get("uddg", [href])[0]
            snippet = node.select_one(".result__snippet")
            results.append({"title": link.get_text(strip=True), "url": href, "snippet": snippet.get_text(" ", strip=True) if snippet else ""})
        if not results:
            response = await client.get("https://www.bing.com/search", params={"q": query})
            for node in BeautifulSoup(response.text, "html.parser").select("li.b_algo"):
                link = node.select_one("h2 a")
                if link:
                    snippet = node.select_one("p")
                    results.append({"title": link.get_text(strip=True), "url": link.get("href"), "snippet": snippet.get_text(" ", strip=True) if snippet else ""})
    if not results:
        raise RuntimeError("Pencarian tidak memberi hasil.")
    return results[:6]


async def image_search(query: str) -> list[dict]:
    async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers={"user-agent": UA}) as client:
        response = await client.get("https://www.bing.com/images/search", params={"q": query})
    results = []
    for node in BeautifulSoup(response.text, "html.parser").select("a.iusc[m]"):
        try:
            import json

            meta = json.loads(node["m"])
            results.append({"url": meta["murl"], "title": meta.get("t", "")})
        except (ValueError, KeyError):
            continue
    if not results:
        raise RuntimeError("Gambar tidak ditemukan.")
    return results[:8]

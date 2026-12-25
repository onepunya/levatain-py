import asyncio
import ipaddress
import os
import re
import socket
from urllib.parse import parse_qs, urljoin, urlparse, quote

import httpx
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
from src.util.logger import logger


async def assert_public_url(url: str) -> str:
    parsed = urlparse(str(url or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Only http/https URLs are allowed.")
    if parsed.username or parsed.password:
        raise ValueError("URL berisi kredensial ditolak.")
    host = parsed.hostname.lower()
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("Alamat lokal diblokir.")
    try:
        records = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise ValueError(f"Host not found: {host}")
    for record in records:
        if not ipaddress.ip_address(record[4][0].split("%")[0]).is_global:
            raise ValueError("Alamat jaringan privat diblokir.")
    return parsed.geturl()


async def safe_fetch(url: str, method: str = "GET", headers: dict | None = None, body=None, max_bytes: int = 1_500_000) -> dict:
    headers = {
        "user-agent": UA,
        "accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        "accept-language": "id-ID,id;q=0.9,en;q=0.8",
        **(headers or {}),
    }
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


STOPWORDS = frozenset(
    "the and for with what how you your from about into info information latest news "
    "yang dan untuk dari dengan apa cara itu ini tentang terbaru berita".split()
)


def relevant(query: str, results: list[dict]) -> list[dict]:
    words = {w for w in re.findall(r"\w+", query.lower()) if len(w) > 2 and w not in STOPWORDS}
    if not words:
        return results
    need = 1 if len(words) < 3 else 2

    def hits(item: dict) -> int:
        blob = f"{item['title']} {item['snippet']} {item['url']}".lower()
        return sum(w in blob for w in words)

    return [r for r in results if hits(r) >= need]


def _scrape(html: str, row: str, link: str, snippet: str) -> list[dict]:
    results = []
    for node in BeautifulSoup(html, "html.parser").select(row):
        anchor = node.select_one(link)
        if not anchor:
            continue
        href = anchor.get("href", "")
        href = parse_qs(urlparse(href).query).get("uddg", [href])[0]
        text = node.select_one(snippet)
        results.append({"title": anchor.get_text(" ", strip=True), "url": href, "snippet": text.get_text(" ", strip=True) if text else ""})
    return results


async def _duckduckgo(client, query):
    response = await client.post("https://html.duckduckgo.com/html/", data={"q": query})
    return _scrape(response.text, ".result", "a.result__a", ".result__snippet")


async def _mojeek(client, query):
    response = await client.get("https://www.mojeek.com/search", params={"q": query})
    return _scrape(response.text, "ul.results-standard li", "h2 a", "p.s")


async def _bing(client, query):
    response = await client.get("https://www.bing.com/search", params={"q": query})
    return _scrape(response.text, "li.b_algo", "h2 a", "p")


async def _wikipedia(client, query):
    found = []
    for lang in ("id", "en"):
        response = await client.get(
            f"https://{lang}.wikipedia.org/w/api.php",
            params={"action": "query", "list": "search", "srsearch": query, "srlimit": 4, "format": "json"},
        )
        for row in response.json().get("query", {}).get("search", []):
            found.append({
                "title": row["title"],
                "url": f"https://{lang}.wikipedia.org/wiki/{quote(row['title'].replace(' ', '_'))}",
                "snippet": BeautifulSoup(row.get("snippet", ""), "html.parser").get_text(),
            })
    return found


async def _langsearch(query: str, key: str) -> list[dict]:
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(
            "https://api.langsearch.com/v1/web-search",
            headers={"Authorization": f"Bearer {key}"},
            json={"query": query, "count": 6},
        )
    if response.status_code != 200:
        raise RuntimeError(f"HTTP {response.status_code}: {response.text[:150]}")
    rows = response.json()["data"]["webPages"]["value"]
    return [
        {"title": r.get("name") or r["url"], "url": r["url"], "snippet": (r.get("snippet") or "")[:500]}
        for r in rows
    ]


async def web_search(query: str) -> list[dict]:
    key = os.environ.get("LANGSEARCH_API_KEY", "").strip()
    if key:
        try:
            results = await _langsearch(query, key)
            logger.info(f"[search] langsearch: {len(results)} results")
            if results:
                return results
        except Exception as exc:
            logger.warn(f"[search] langsearch: {type(exc).__name__}: {exc}")
    headers = {"user-agent": UA, "accept-language": "id-ID,id;q=0.9,en;q=0.8"}
    async with httpx.AsyncClient(timeout=10, follow_redirects=True, headers=headers) as client:
        for engine in (_duckduckgo, _mojeek, _bing, _wikipedia):
            name = engine.__name__.strip("_")
            try:
                found = await engine(client, query)
            except Exception as exc:
                logger.warn(f"[search] {name}: {type(exc).__name__}: {exc}")
                continue
            results = relevant(query, found)
            logger.info(f"[search] {name}: {len(results)} of {len(found)} results match")
            if results:
                return results[:6]
    raise RuntimeError("No search engine returned relevant results.")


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
        raise RuntimeError("Image not found.")
    return results[:8]

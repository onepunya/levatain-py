import httpx

from src.ai import web
from src.config import config_ref


def enabled() -> bool:
    return bool(config_ref().firecrawl_key)


async def scrape(url: str, formats: list, steps: list) -> dict:
    await web.assert_public_url(url)
    settings = config_ref()
    body = {"url": url, "formats": formats, "timeout": 45000}
    actions = []
    for kind, value in steps:
        if kind == "wait":
            actions.append({"type": "wait", "milliseconds": value})
        elif kind == "wait_for":
            actions.append({"type": "wait", "selector": value})
        elif kind == "click":
            actions.append({"type": "click", "selector": value})
        else:
            actions.append({"type": "scroll", "direction": "down"})
    if actions:
        body["actions"] = actions
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            f"{settings.firecrawl_url.rstrip('/')}/scrape",
            headers={"authorization": f"Bearer {settings.firecrawl_key}"},
            json=body,
        )
    if response.status_code >= 400:
        reason = {401: "API key ditolak", 402: "kredit habis", 429: "rate limit"}.get(response.status_code, "gagal")
        raise RuntimeError(f"Firecrawl {reason} (HTTP {response.status_code})")
    data = response.json()
    if data.get("success") is False:
        raise RuntimeError(f"Firecrawl: {str(data.get('error'))[:200]}")
    return data.get("data") or {}

import base64
import json
import re

import httpx

from src.util.logger import logger
from src.util.utils import base64_to_buffer

PHOTIU_BASE = "https://www.photiu.ai"
UA = (
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/137.0.0.0 Mobile Safari/537.36"
)


def _ext_from_mime(mime: str = "image/jpeg") -> str:
    return (mime.split("/")[1] if "/" in mime else "jpg").split(";")[0]


async def upscale_image(buffer: bytes, mime: str = "image/jpeg"):
    cookie_header = ""
    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            response = await client.get(
                f"{PHOTIU_BASE}/id/image-upscaler",
                headers={"user-agent": UA, "accept-language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7"},
            )
            jar = {}
            for cookie in response.headers.get_list("set-cookie"):
                pair = cookie.split(";")[0]
                if "=" not in pair:
                    continue
                key, value = pair.split("=", 1)
                jar[key.strip()] = value.strip()
            cookie_header = "; ".join(f"{key}={value}" for key, value in jar.items())
    except Exception as exc:
        logger.warn(f"[photiu] failed to get session cookie: {exc}, continuing without cookie...")
    params = json.dumps({"mode": "upscale", "level": "default"})
    headers = {
        "accept": "*/*",
        "accept-language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
        "origin": PHOTIU_BASE,
        "referer": f"{PHOTIU_BASE}/id/image-upscaler",
        "user-agent": UA,
        "x-paramsjs": params,
        "x-priceparams": params,
    }
    if cookie_header:
        headers["cookie"] = cookie_header
    files = {"upfile": (f"upload.{_ext_from_mime(mime)}", buffer, mime)}
    async with httpx.AsyncClient(timeout=90, follow_redirects=True) as client:
        response = await client.post(f"{PHOTIU_BASE}/api/tools/img_improve", headers=headers, files=files)
    content_type = response.headers.get("content-type", "")
    if "application/json" in content_type:
        try:
            data = response.json()
        except Exception as exc:
            raise RuntimeError(f"Could not read the photiu response: {exc}") from exc
        if response.status_code >= 400:
            raise RuntimeError(data.get("message") or data.get("error") or f"HTTP {response.status_code}")
        url = (
            data.get("url")
            or (data.get("data") or {}).get("url")
            or (data.get("result") or {}).get("url")
            or data.get("output_url")
            or (data.get("data") or {}).get("output_url")
            or data.get("image")
        )
        if url:
            return url
        b64 = (data.get("data") or {}).get("base64") or data.get("base64")
        if b64:
            return base64_to_buffer(b64)
        raise RuntimeError(f"Unrecognized photiu response: {json.dumps(data)[:150]}")
    if content_type.startswith("image/"):
        return response.content
    raise RuntimeError(f"Upscale failed ({response.status_code}): {response.text[:150] or 'unknown response'}")

import asyncio
import base64
import json
import re
import time

import httpx

from src.util.logger import logger

BASE = "https://www.techgrapple.com"
HEADERS = {
    "accept": "*/*",
    "origin": BASE,
    "referer": f"{BASE}/online-tools/free-ai-text-to-image-generation-with-flux-1-1/",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
}
MODELS = ("sana-sprint", "flux2-klein", "qwen-image-flash", "z-image-turbo", "schnell")
MODEL_BUDGET_MS = 60000


async def _read_json(response: httpx.Response, label: str) -> dict:
    raw = response.text
    try:
        return json.loads(raw)
    except Exception as exc:
        raise RuntimeError(f"{label}_NOT_JSON ({response.status_code}): {raw[:120]}") from exc


async def _submit(client: httpx.AsyncClient, model: str, prompt: str, width: int, height: int) -> str:
    fields = {
        "model": model,
        "prompt": prompt,
        "width": str(width),
        "height": str(height),
        "guidance": "0",
        "seed_type": "random",
        "seed_value": "",
    }
    response = await client.post(f"{BASE}/flux-image/generate", headers=HEADERS, data=fields, timeout=15)
    data = await _read_json(response, "GENERATE")
    task_id = data.get("task_id")
    if not task_id:
        raise RuntimeError(f"NO_TASK_ID: {json.dumps(data)[:120]}")
    return str(task_id)


async def _to_buffer(client: httpx.AsyncClient, image) -> bytes:
    if not isinstance(image, str):
        raise RuntimeError("IMAGE_FORMAT_UNKNOWN")
    if re.match(r"^https?://", image, re.I):
        response = await client.get(image, timeout=30)
        if response.status_code >= 400:
            raise RuntimeError(f"DOWNLOAD_FAILED: {response.status_code}")
        return response.content
    return base64.b64decode(re.sub(r"^data:[^,]*,", "", image))


async def _run_model(client: httpx.AsyncClient, model: str, prompt: str, width: int, height: int) -> bytes:
    started = time.time()
    task_id = None
    while task_id is None:
        if (time.time() - started) * 1000 >= MODEL_BUDGET_MS:
            raise RuntimeError("GENERATION_TIMEOUT")
        try:
            task_id = await _submit(client, model, prompt, width, height)
        except Exception as exc:
            if "request_in_progress" not in str(exc):
                raise
            await asyncio.sleep(2)
    while (time.time() - started) * 1000 < MODEL_BUDGET_MS:
        await asyncio.sleep(1.5)
        response = await client.get(f"{BASE}/flux-image/status/{task_id}", headers=HEADERS, timeout=10)
        result = await _read_json(response, "STATUS")
        if result.get("status") == "done":
            buffer = await _to_buffer(client, result.get("image"))
            if len(buffer) < 1000:
                raise RuntimeError("IMAGE_TOO_SMALL")
            return buffer
        if result.get("status") == "failed":
            raise RuntimeError("GENERATION_FAILED")
    raise RuntimeError("GENERATION_TIMEOUT")


async def generate_techgrapple(prompt: str, width: int = 1024, height: int = 768) -> bytes:
    last_error = None
    async with httpx.AsyncClient(follow_redirects=True) as client:
        for model in MODELS:
            started = time.time()
            try:
                buffer = await _run_model(client, model, prompt, width, height)
                logger.info(f"[imagine] {model} selesai dalam {round((time.time() - started) * 1000)} ms")
                return buffer
            except Exception as exc:
                last_error = exc
                logger.warn(f"[imagine] {model} gagal: {exc}")
    raise last_error or RuntimeError("Techgrapple failed")

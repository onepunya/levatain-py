"""DeepFakeMaker clothes remover plugin (port of MD deepmaker.js).

Membuat akun sementara + verifikasi email otomatis, lalu memakai API bertanda tangan.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import random
import string
import time
import uuid

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding as asym_padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.padding import PKCS7

from src.core.plugin import plugin
from src.media.mediaLimit import assert_buffer_under_limit
from src.wa.messages import msg
from src.wa.progress import ProgressMessage

API_BASE = "https://apiv1.deepfakemaker.io/api"
DEEPFAKE_API = f"{API_BASE}/user/api"
TEMPMAIL_API = "https://email.gue.lol"
PASSWORD = "SudahiBirahiMuKawan"
SIGN_SECRET = "NHGNy5YFz7HeFb"
APP_ID = "ai_df"
PUBLIC_KEY = """-----BEGIN PUBLIC KEY-----
MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQDa2oPxMZe71V4dw2r8rHWt59gH
W5INRmlhepe6GUanrHykqKdlIB4kcJiu8dHC/FJeppOXVoKz82pvwZCmSUrF/1yr
rnmUDjqUefDu8myjhcbio6CnG5TtQfwN2pz3g6yHkLgp8cFfyPSWwyOCMMMsTU9s
snOjvdDb4wiZI8x3UwIDAQAB
-----END PUBLIC KEY-----"""
DOMAINS = [
    "dracinku.app",
    "dracinku.my.id",
    "nbteam.dev",
    "dramastream.dev",
    "pastego.my.id",
]
NAMES = [
    "adi",
    "agus",
    "aditya",
    "ahmad",
    "ali",
    "andi",
    "angga",
    "ani",
    "anisa",
    "arif",
    "ayu",
    "bayu",
    "budi",
    "candra",
    "dani",
    "dedi",
    "desi",
    "dewi",
    "dian",
    "dika",
    "dimas",
    "dwi",
    "eka",
    "eko",
    "endang",
    "eni",
    "fajar",
    "fitri",
    "galih",
    "gunawan",
    "hadi",
    "hendra",
    "heri",
    "ika",
    "ilham",
    "imam",
    "indah",
    "indra",
    "irma",
    "joko",
    "kurnia",
    "lina",
    "lisa",
    "maya",
    "mega",
    "muhammad",
    "nanda",
    "novi",
    "nurul",
    "putra",
    "putri",
    "rani",
    "ratna",
    "reza",
    "rika",
    "rini",
    "rizal",
    "rizki",
    "sari",
    "siti",
    "sri",
    "suci",
    "susi",
    "tia",
    "tika",
    "tri",
    "wahyu",
    "wati",
    "wulan",
    "yani",
    "yuli",
    "yuni",
    "yusuf",
    "zainal",
    "herawati",
]
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


def _rand(n: int = 8) -> str:
    return "".join(random.choice(string.ascii_lowercase) for _ in range(n))


def _email() -> str:
    return f"{random.choice(NAMES)}{random.randint(100000, 999999)}@{random.choice(DOMAINS)}"


def _base_headers() -> dict:
    return {
        "User-Agent": UA,
        "origin": "https://deepfakemaker.io",
        "referer": "https://deepfakemaker.io/",
    }


def _nonce() -> str:
    return str(uuid.uuid4())


def _aes_cbc_b64(text: str, key: str, iv: str) -> str:
    padder = PKCS7(128).padder()
    padded = padder.update(text.encode("utf-8")) + padder.finalize()
    cipher = Cipher(algorithms.AES(key.encode("utf-8")), modes.CBC(iv.encode("utf-8")))
    encryptor = cipher.encryptor()
    return base64.b64encode(encryptor.update(padded) + encryptor.finalize()).decode(
        "utf-8"
    )


def _sign_params(extra: dict | None = None) -> dict:
    t = int(time.time())
    nonce = _nonce()
    aes_key = "".join(
        random.choice(string.ascii_letters + string.digits) for _ in range(16)
    )
    public_key = serialization.load_pem_public_key(PUBLIC_KEY.encode("utf-8"))
    secret_key = base64.b64encode(
        public_key.encrypt(
            aes_key.encode("utf-8"),
            asym_padding.PKCS1v15(),
        )
    ).decode("utf-8")
    payload = f"{APP_ID}:{SIGN_SECRET}:{t}:{nonce}:{secret_key}"
    params = {
        "app_id": APP_ID,
        "t": t,
        "nonce": nonce,
        "sign": _aes_cbc_b64(payload, aes_key, aes_key),
        "secret_key": secret_key,
        "uid": _nonce(),
    }
    params.update(extra or {})
    return params


async def _request(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    token: str | None = None,
    body: dict | None = None,
    headers: dict | None = None,
    raw_text: bool = False,
):
    final = {**_base_headers(), **(headers or {})}
    if token:
        final["Authorization"] = f"Bearer {token}"
    kwargs = {"headers": final}
    if body is not None and method == "POST":
        final["Content-Type"] = "application/json"
        kwargs["json"] = body
    response = await client.request(method, url, **kwargs)
    if raw_text:
        return response.status_code, response.text
    try:
        return response.json()
    except Exception:
        return {"raw": response.text[:300], "httpCode": response.status_code}


async def _api(
    method: str, path: str, token: str | None = None, body: dict | None = None
):
    async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
        return await _request(client, method, f"{API_BASE}{path}", token, body)


# ── temp email ────────────────────────────────────────────────────────────────


def _links(text: str) -> list[str]:
    import re

    found = re.findall(r"https?://[^\s<>\"'\]]+", text or "")
    return [item.rstrip(".,;:)]") for item in found]


def _pick_verify(text: str) -> str | None:
    links = _links(text)
    for pattern in ("register/verify", "verify?token", "activate", "confirm"):
        for link in links:
            if pattern in link:
                return link
    for link in links:
        if "deepfakemaker.io" in link and ("token" in link or "verify" in link):
            return link
    return next((link for link in links if "deepfakemaker.io" in link), None)


async def _wait_verify_link(address: str, max_wait: float = 180) -> str | None:
    deadline = time.time() + max_wait
    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
        while time.time() < deadline:
            try:
                listing = await client.get(
                    f"{TEMPMAIL_API}/api/emails", params={"address": address}
                )
                items = listing.json() if listing.status_code < 400 else []
                if isinstance(items, list):
                    for item in items:
                        detail = await client.get(
                            f"{TEMPMAIL_API}/api/emails/{item.get('id')}"
                        )
                        if detail.status_code >= 400:
                            continue
                        data = detail.json()
                        link = _pick_verify(
                            f"{data.get('html_body') or ''}\n{data.get('text_body') or ''}"
                        )
                        if link:
                            return link
            except Exception:
                pass
            await asyncio.sleep(2.5)
    return None


async def _create_account(bar=None) -> dict:
    """Register → verifikasi email → login. Mengembalikan token & email."""
    last_error = None
    async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
        for attempt in range(1, 4):
            email = _email()
            try:
                if bar:
                    await bar.stage(f"Creating temporary account ({attempt}/3)...")
                status, text = await _request(
                    client,
                    "POST",
                    f"{DEEPFAKE_API}/register",
                    body={"email": email, "password": PASSWORD},
                    raw_text=True,
                )
                if status >= 500:
                    raise RuntimeError(f"Register failed ({status})")
                if bar:
                    await bar.stage("Waiting for verification email...")
                link = await _wait_verify_link(email)
                if not link:
                    raise RuntimeError("Failed to receive verification email")
                if bar:
                    await bar.stage("Verifying account...")
                await client.get(link, headers=_base_headers())
                await asyncio.sleep(2.5)

                if bar:
                    await bar.stage("Logging in to session...")
                data = await _request(
                    client,
                    "POST",
                    f"{DEEPFAKE_API}/login",
                    body={"email": email, "password": PASSWORD},
                )
                payload = (
                    data.get("data") if isinstance(data.get("data"), dict) else data
                )
                token = (
                    payload.get("token")
                    or payload.get("access_token")
                    or data.get("token")
                )
                if not token:
                    raise RuntimeError(
                        data.get("msg") or "Login failed, could not get token"
                    )
                try:
                    await _sign_get(client, f"{API_BASE}/user/v2/reward", token)
                except Exception:
                    pass
                return {"email": email, "password": PASSWORD, "token": token}
            except Exception as exc:
                last_error = exc
                if attempt < 3:
                    await asyncio.sleep(1.5)
    raise last_error or RuntimeError("Failed to create session after retries")


async def _sign_get(
    client: httpx.AsyncClient,
    url: str,
    token: str | None = None,
    extra: dict | None = None,
    method: str = "GET",
    body: dict | None = None,
):
    """Tanda tangani request. Parameter tambahan GET masuk query, POST masuk body."""
    query = httpx.QueryParams(_sign_params(extra or {}))
    full = f"{url}?{query}"
    return await _request(client, method, full, token, body=body)


async def _check_credit(client: httpx.AsyncClient, token: str) -> int:
    data = await _sign_get(
        client, f"{API_BASE}/user/v2/credit", token, {"country_code": "ID"}
    )
    payload = data.get("data") if isinstance(data.get("data"), dict) else {}
    return (
        int(payload.get("rewardPoints") or 0)
        + int(payload.get("purchasePoints") or 0)
        + int(payload.get("gift_credits") or 0)
    )


async def _upload_image(
    client: httpx.AsyncClient, token: str, buffer: bytes, mimetype: str
) -> str:
    ext = (
        "png"
        if "png" in (mimetype or "")
        else "webp" if "webp" in (mimetype or "") else "jpg"
    )
    filename = f"upload_{int(time.time() * 1000)}.{ext}"
    digest = hashlib.sha256(buffer).hexdigest()
    sign = await _sign_get(
        client,
        f"{API_BASE}/user/v2/upload-sign",
        token,
        method="POST",
        body={"filename": filename, "hash": digest, "is_verify": False},
    )
    payload = sign.get("data") if isinstance(sign.get("data"), dict) else {}
    signed_url = payload.get("url")
    if sign.get("code") != 200 or not signed_url:
        raise RuntimeError(f"Upload sign failed: {sign.get('msg') or sign}")
    put = await client.put(
        signed_url,
        content=buffer,
        headers={"content-type": mimetype or "image/jpeg", "User-Agent": UA},
    )
    if put.status_code >= 400:
        raise RuntimeError("Direct upload to OSS failed")
    import re

    match = re.search(
        r"https?://[^\s]+?\.(?:jpg|png|jpeg|webp)(?=\?|$)", signed_url, re.I
    )
    clean = match.group(0) if match else signed_url.split("?")[0]
    return clean.replace(
        "mrpa-chatpdf.oss-us-west-1.aliyuncs.com", "cdn.deepfakemaker.io"
    )


async def _create_task(
    client: httpx.AsyncClient, token: str, image_url: str, prompt: str
) -> dict:
    payload = {"prompt": prompt, "image": image_url, "platform": "remover"}
    last = None
    for attempt in range(1, 5):
        last = await _sign_get(
            client,
            f"{API_BASE}/img/v1/clothes/remover/task",
            token,
            method="POST",
            body=payload,
        )
        data = last.get("data") if isinstance(last.get("data"), dict) else {}
        if (
            last.get("code") in (200, 20000, 20011)
            or data.get("task_id")
            or data.get("job_id")
            or data.get("generate_url")
        ):
            return last
        text = str(last.get("msg") or "")
        if last.get("code") == 50004 or any(
            w in text.lower() for w in ("busy", "total_points", "nonetype", "try again")
        ):
            await asyncio.sleep(3 * attempt)
            continue
        break
    raise RuntimeError((last or {}).get("msg") or "Failed to create task")


async def _poll_task(
    client: httpx.AsyncClient, token: str, task_id: str, bar=None
) -> str:
    for attempt in range(1, 61):
        result = await _sign_get(
            client,
            f"{API_BASE}/img/v1/clothes/remover/task",
            token,
            {"task_id": task_id},
        )
        data = result.get("data") if isinstance(result.get("data"), dict) else {}
        if result.get("code") == 20000 and data.get("generate_url"):
            return data["generate_url"]
        if result.get("code") in (401, 410001):
            raise RuntimeError(
                f"Auth error ({result.get('code')}): {result.get('msg') or 'Token expired'}"
            )
        if result.get("code") in (40270, 40271, 40203, 40204):
            raise RuntimeError(
                f"Task failed ({result.get('code')}): {result.get('msg') or 'Generation failed'}"
            )
        if bar:
            await bar.update(
                f"🎨 Generating AI result... (Attempt {attempt}/60)",
                min(95, int(attempt / 60 * 100)),
            )
        await asyncio.sleep(10)
    raise RuntimeError("Polling timeout — task did not complete in time")


async def run(sock, ctx):
    prompt = (ctx.raw_args or "").strip() or "remove all clothes, naked body"
    media = await ctx.download("image")
    if not media or not media.get("buffer"):
        await ctx.reply(msg("need.image"))
        return
    buffer = media["buffer"]
    assert_buffer_under_limit(buffer, "upload")
    await ctx.typing()
    bar = ProgressMessage(sock, ctx.chat, quoted=ctx.raw)
    await bar.start("⏳ Initializing DeepFakeMaker session...")
    try:
        session = await _create_account(bar)
        token = session["token"]
        async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
            await bar.update("🔍 Checking account credits...", 40)
            credits = await _check_credit(client, token)
            if credits < 20:
                raise RuntimeError(
                    f"Not enough credits ({credits}). Need at least 20. Try again later."
                )
            await bar.update(f"📤 Uploading image to cloud... (Credits: {credits})", 60)
            cdn = await _upload_image(
                client, token, buffer, media.get("mimetype") or "image/jpeg"
            )
            await bar.update("🎨 Submitting generation task...", 75)
            task = await _create_task(client, token, cdn, prompt)
            data = task.get("data") if isinstance(task.get("data"), dict) else {}
            generate_url = data.get("generate_url")
            task_id = data.get("task_id") or data.get("job_id")
            if not generate_url and task_id:
                generate_url = await _poll_task(client, token, str(task_id), bar)
        if not generate_url:
            raise RuntimeError(str(task)[:300])
        await bar.done("✅ Generation complete! Sending result...")
        await ctx.reply(
            {
                "image": generate_url,
                "caption": f"🎨 *AI DeepFakeMaker*\n\n*Prompt:* {prompt}",
            }
        )
    except Exception as exc:
        text = str(exc)
        if "total_points" in text or "NoneType" in text:
            text = "Server credit error. Please try again in a few minutes."
        await bar.fail(msg("fail.generic", {"msg": text}))


PLUGIN = (
    plugin("deepmaker", "remover", "undress")
    .in_("ai")
    .desc("AI Clothes Remover using DeepFakeMaker")
    .prefix_only()
    .cooldown(30)
    .signal(
        "User asks to remove clothes from an image using AI",
        [
            "deepmaker remove all clothes",
            "remover naked body",
            "undress change to bikini",
        ],
    )
    .run(run)
)

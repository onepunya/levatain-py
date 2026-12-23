"""Async Python port of src/api/aisongmaker.js. Keep endpoint and payload parity."""
import asyncio
import base64
import hashlib
import json
import os
import secrets
import time
from pathlib import Path
from urllib.parse import quote, unquote, urlencode, urlparse, parse_qs

import httpx
from src.util.logger import logger

BASE_URL = "https://www.aisongmaker.io"
SUPABASE_URL = "https://yeppcqwsdijdkjlsesnl.supabase.co"
DEFAULT_ANON_KEY = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InllcHBjcXdzZGlqZGtqbHNlc25sIiwicm9sZSI6ImFub24iLCJpYXQiOjE3MzQ2MjQwOTUsImV4cCI6MjA1MDIwMDA5NX0.A6BT-UIcCeKCCA4v-tdg4hFFOe_Qri4PvsM9aaw3h0k"
)
COOKIE_NAME = "sb-yeppcqwsdijdkjlsesnl-auth-token"
SESSION_FILE = Path(__file__).resolve().parents[2] / ".aisong-session.json"
TEMPMAIL_API = "https://email.gue.lol"
TEMPMAIL_DOMAINS = ["dracinku.app", "dracinku.my.id", "nbteam.dev", "pastego.my.id"]
BROWSER_HEADERS = {
    "accept-language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
    "sec-ch-ua": '"Chromium";v="137", "Not/A)Brand";v="24"',
    "sec-ch-ua-mobile": "?1",
    "sec-ch-ua-platform": '"Android"',
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin",
}
DONE = ("succeeded", "success", "completed", "done")
FAILED = ("failed", "error", "canceled", "cancelled")


class AisongMakerError(RuntimeError):
    def __init__(self, message, status=0, body=None):
        super().__init__(message)
        self.status, self.body = status, body


def _decode_jwt(token):
    try:
        part = token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    except (IndexError, ValueError, TypeError):
        return {}


def extract_id(data):
    if isinstance(data, str):
        return data
    if not isinstance(data, dict):
        return None
    inner = data.get("data") if isinstance(data.get("data"), dict) else {}
    keys = ("id", "songId", "song_id", "generationId", "generation_id")
    return next((src[k] for src in (data, inner) for k in keys if src.get(k)), None)


def _status(data):
    if not isinstance(data, dict):
        return ""
    inner = data.get("data") if isinstance(data.get("data"), dict) else {}
    return str(data.get("status") or inner.get("status") or "").lower()


def _finished(data):
    return _status(data) in DONE


def _failed(data):
    return _status(data) in FAILED


def _unwrap(data):
    return data["data"] if isinstance(data, dict) and data.get("data") is not None else data


class AisongMakerClient:
    def __init__(self, access_token=None, refresh_token=None, anon_key=None, on_session_update=None):
        self.access_token = access_token or os.getenv("AISONG_ACCESS_TOKEN", "")
        self.refresh_token = refresh_token or os.getenv("AISONG_REFRESH_TOKEN", "")
        self.anon_key = anon_key or os.getenv("AISONG_ANON_KEY", DEFAULT_ANON_KEY)
        self.on_session_update = on_session_update
        self._refresh_lock = asyncio.Lock()

    def load(self):
        try:
            saved = json.loads(SESSION_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        self.access_token = saved.get("accessToken") or self.access_token
        self.refresh_token = saved.get("refreshToken") or self.refresh_token
        if not (self.access_token or self.refresh_token):
            raise AisongMakerError(
                "Sesi AisongMaker belum ada. Salin .aisong-session.json milik akunmu ke folder bot, "
                "atau isi AISONG_ACCESS_TOKEN dan AISONG_REFRESH_TOKEN di .env.", 401
            )

    def set_session(self, access_token=None, refresh_token=None):
        if access_token:
            self.access_token = access_token
        if refresh_token:
            self.refresh_token = refresh_token

    @property
    def user_id(self):
        return _decode_jwt(self.access_token).get("sub")

    @property
    def cookie_header(self):
        session = [self.access_token, self.refresh_token, None, None, None]
        from urllib.parse import quote
        return f"{COOKIE_NAME}={quote(json.dumps(session, separators=(',', ':')), safe='')}"

    def _save(self):
        try:
            SESSION_FILE.write_text(json.dumps({
                "accessToken": self.access_token, "refreshToken": self.refresh_token
            }), encoding="utf-8")
            SESSION_FILE.chmod(0o600)
        except OSError as exc:
            logger.warn(f"[aisong] gagal simpan sesi: {exc}")

    async def ensure_session(self, min_credit: int = 10, force_new: bool = False, on_status=None) -> dict:
        """Pastikan ada sesi valid. Kalau kosong/kredit habis, buat akun baru otomatis."""
        async def status(text):
            if not on_status:
                return None
            result = on_status(text)
            if asyncio.iscoroutine(result):
                await result

        await status("Memeriksa akun")
        if not self.access_token and not self.refresh_token:
            self._load_silent()
        if not force_new:
            payload = _decode_jwt(self.access_token)
            now = int(time.time())
            session_ok = False
            if self.access_token and self.refresh_token and payload.get("exp") and payload["exp"] > now + 60:
                session_ok = True
            elif self.access_token and self.refresh_token:
                try:
                    await self.refresh_session()
                    session_ok = True
                except Exception:
                    pass
            if session_ok:
                try:
                    profile = await self.get_profile()
                    credit = int(profile.get("credit") or 0) if isinstance(profile, dict) else 0
                    if credit >= min_credit:
                        return {"email": profile.get("email") or payload.get("email"), "fresh": False, "credit": credit}
                except Exception:
                    pass
        created = await self.auto_login(on_status=on_status)
        return {**created, "credit": 20}

    def _load_silent(self) -> None:
        try:
            saved = json.loads(SESSION_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        self.access_token = saved.get("accessToken") or self.access_token
        self.refresh_token = saved.get("refreshToken") or self.refresh_token

    @staticmethod
    def _temp_email() -> str:
        name = "".join(secrets.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(8))
        return f"{name}{int(time.time()):x}@{secrets.choice(TEMPMAIL_DOMAINS)}"

    @staticmethod
    def _extract_verify_link(text: str) -> str | None:
        import re

        for match in re.findall(r"https://[^\s\"'<>]+", text or ""):
            link = match.replace("&amp;", "&").rstrip(".,;:)]")
            if "/auth/v1/verify?" in link:
                return link
        return None

    async def _wait_verify_link(self, address: str, max_wait: float = 120, interval: float = 2.5) -> str | None:
        deadline = time.time() + max_wait
        async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
            while time.time() < deadline:
                try:
                    listing = await client.get(f"{TEMPMAIL_API}/api/emails", params={"address": address})
                    items = listing.json() if listing.status_code < 400 else []
                    if isinstance(items, list):
                        for item in items:
                            detail = await client.get(f"{TEMPMAIL_API}/api/emails/{item.get('id')}")
                            if detail.status_code >= 400:
                                continue
                            body = detail.json()
                            link = self._extract_verify_link(
                                f"{body.get('text_body') or ''}\n{body.get('html_body') or ''}"
                            )
                            if link:
                                return link
                except Exception:
                    pass
                await asyncio.sleep(interval)
        return None

    async def auto_login(self, email: str | None = None, on_status=None) -> dict:
        """Buat akun AisongMaker lewat OTP email sementara, lalu simpan sesi."""
        async def status(text):
            if not on_status:
                return None
            result = on_status(text)
            if asyncio.iscoroutine(result):
                await result

        await status("Create new akun")
        address = email or self._temp_email()
        verifier = secrets.token_urlsafe(32)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        callback = f"{BASE_URL}/api/auth/callback?redirect=/&referral_url=/"
        async with httpx.AsyncClient(timeout=120, follow_redirects=False) as client:
            send = await client.post(
                f"{SUPABASE_URL}/auth/v1/otp?redirect_to={quote(callback, safe='')}",
                headers={"apikey": self.anon_key, "content-type": "application/json", "origin": BASE_URL},
                json={
                    "email": address,
                    "data": {},
                    "create_user": True,
                    "gotrue_meta_security": {},
                    "code_challenge": challenge,
                    "code_challenge_method": "s256",
                },
            )
            if send.status_code >= 400:
                raise AisongMakerError("Failed to send verification email", send.status_code, send.text[:300])

            await status("Menunggu email verifikasi")
            link = await self._wait_verify_link(address)
            if not link:
                raise AisongMakerError("Verification email did not arrive", 408, {"email": address})

            await status("Verifikasi akun")
            verify = await client.get(link)
            location = verify.headers.get("location") or ""
            access_token = refresh_token = None

            if "/api/auth/callback" in location:
                cb = await client.get(
                    location,
                    headers={"cookie": f"{COOKIE_NAME}-code-verifier={verifier}"},
                )
                for raw_cookie in cb.headers.get_list("set-cookie"):
                    if raw_cookie.startswith(f"{COOKIE_NAME}="):
                        try:
                            session = json.loads(unquote(raw_cookie.split(";")[0][len(COOKIE_NAME) + 1 :]))
                            if isinstance(session, list):
                                access_token, refresh_token = session[0], session[1]
                            else:
                                access_token = session.get("access_token")
                                refresh_token = session.get("refresh_token")
                        except Exception:
                            pass
                        break

            if not access_token and "#" in location:
                params = parse_qs(urlparse(location).fragment)
                access_token = (params.get("access_token") or [None])[0]
                refresh_token = (params.get("refresh_token") or [None])[0]
            if not access_token:
                raise AisongMakerError("Account verification failed", verify.status_code, {"email": address})

        self.access_token = access_token
        self.refresh_token = refresh_token or ""
        self._save()
        if self.on_session_update:
            self.on_session_update({"accessToken": self.access_token, "refreshToken": self.refresh_token})
        return {"email": address, "accessToken": self.access_token, "refreshToken": self.refresh_token, "fresh": True}

    async def refresh_session(self):
        async with self._refresh_lock:
            if not self.refresh_token:
                raise AisongMakerError("refreshToken kosong. Set AISONG_REFRESH_TOKEN.", 401)
            async with httpx.AsyncClient(timeout=300) as client:
                res = await client.post(
                    f"{SUPABASE_URL}/auth/v1/token?grant_type=refresh_token",
                    headers={"apikey": self.anon_key, "content-type": "application/json", "accept": "*/*"},
                    json={"refresh_token": self.refresh_token},
                )
            try:
                data = res.json()
            except ValueError:
                data = res.text
            if res.status_code >= 400 or not isinstance(data, dict) or not data.get("access_token"):
                raise AisongMakerError("Gagal refresh sesi Supabase", res.status_code, data)
            self.access_token = data["access_token"]
            self.refresh_token = data.get("refresh_token") or self.refresh_token
            self._save()
            if self.on_session_update:
                self.on_session_update({"accessToken": self.access_token, "refreshToken": self.refresh_token})
            return data

    async def request(self, path, method="GET", body=None, headers=None, auth=True, retry=True):
        if auth and not self.access_token:
            if self.refresh_token:
                await self.refresh_session()
            else:
                raise AisongMakerError("accessToken kosong. Set AISONG_ACCESS_TOKEN.", 401)
        url = path if path.startswith("http") else BASE_URL + path
        final_headers = {
            "accept": "application/json, text/plain, */*", **BROWSER_HEADERS,
            "referer": f"{BASE_URL}/id/tools/lyrics-to-song",
            **({"cookie": self.cookie_header, "authorization": f"Bearer {self.access_token}"} if auth else {}),
            **(headers or {}),
        }
        async with httpx.AsyncClient(timeout=300) as client:
            res = await client.request(method, url, headers=final_headers, json=body)
        if res.status_code == 401 and retry and auth and self.refresh_token:
            await self.refresh_session()
            return await self.request(path, method, body, headers, auth, False)
        try:
            data = res.json()
        except ValueError:
            data = res.text
        if res.status_code >= 400:
            msg = (data.get("error") or data.get("message")) if isinstance(data, dict) else None
            raise AisongMakerError(str(msg or f"Request gagal ({res.status_code})"), res.status_code, data)
        return data

    async def _supabase(self, path, headers=None):
        return await self.request(SUPABASE_URL + path, headers={
            "apikey": self.anon_key, "accept": "*/*",
            "x-client-info": "@supabase/auth-helpers-nextjs@0.10.0",
            **(headers or {}),
        })

    async def checkin(self):
        return await self.request("/api/checkin", headers={"accept": "*/*"})

    async def get_vibe_seeds(self):
        return await self.request("/api/vibe-seeds")

    async def get_ai_singers(self):
        return await self.request("/api/ai-singers")

    async def get_albums(self):
        return await self.request("/api/albums")

    async def create_song(self, lyrics, title="Judul. Random", styles="Pop", excludeStyles="",
                          voice="", instrumental=False, model=6, type=2, referenceSongUrl=None,
                          coverSongAudioId=None, extendUploadSongAudioId=None, extendStart=None,
                          addVocalsAudioId=None, addInstrumentalAudioId=None, referenceSongDuration=None):
        if not lyrics:
            raise AisongMakerError("lyrics wajib diisi", 400)
        return await self.request("/api/gen/lyrics-to-song-linlong", "POST", {
            "model": model, "lyrics": lyrics, "title": title, "styles": styles,
            "excludeStyles": excludeStyles, "voice": voice, "instrumental": instrumental,
            "type": type, "referenceSongUrl": referenceSongUrl, "coverSongAudioId": coverSongAudioId,
            "extendUploadSongAudioId": extendUploadSongAudioId, "extendStart": extendStart,
            "addVocalsAudioId": addVocalsAudioId, "addInstrumentalAudioId": addInstrumentalAudioId,
            "referenceSongDuration": referenceSongDuration,
        })

    async def get_song_status(self, song_id):
        if not song_id:
            raise AisongMakerError("id lagu wajib diisi", 400)
        return await self.request(f"/api/gen/lyrics-to-song-linlong/{quote(str(song_id), safe='')}")

    async def wait_for_song(self, song_id, interval_ms=3000, timeout_ms=300000, on_progress=None):
        deadline = time.monotonic() + timeout_ms / 1000
        while True:
            data = await self.get_song_status(song_id)
            if on_progress:
                result = on_progress(data)
                if asyncio.iscoroutine(result): await result
            if _finished(data): return data
            if _failed(data): raise AisongMakerError("Generasi lagu gagal", 422, data)
            if time.monotonic() >= deadline:
                raise AisongMakerError("Timeout menunggu lagu selesai", 408, data)
            await asyncio.sleep(interval_ms / 1000)

    async def generate_song(self, interval_ms=3000, timeout_ms=300000, on_progress=None, **payload):
        created = await self.create_song(**payload)
        if _finished(created): return created
        song_id = extract_id(created)
        if not song_id:
            raise AisongMakerError("Respons tidak berisi id lagu", 502, created)
        return await self.wait_for_song(song_id, interval_ms, timeout_ms, on_progress)

    async def presign_song_upload(self, file_name="audio.mp3", file_type="audio/mpeg", file_header=""):
        res = await self.request("/api/songPreSignUrl", "POST", {
            "method": "POST", "fileType": file_type, "fileName": file_name, "fileHeader": file_header
        }, {"Referer": f"{BASE_URL}/ai-song-cover-generator"})
        return _unwrap(res)

    async def upload_song_audio(self, data, file_name="audio.mp3", file_type="audio/mpeg"):
        if not isinstance(data, (bytes, bytearray)) or not data:
            raise AisongMakerError("Buffer audio kosong", 400)
        file_header = base64.b64encode(data[:16]).decode()
        pre = await self.presign_song_upload(file_name, file_type, file_header) or {}
        signed_url, public_url = pre.get("signedUrl") or pre.get("url"), pre.get("url")
        if not signed_url or not public_url:
            raise AisongMakerError("Respons presign tidak lengkap", 502, pre)
        async with httpx.AsyncClient(timeout=300) as client:
            put = await client.put(signed_url, content=data, headers={"content-type": file_type or "audio/mpeg"})
        if put.status_code >= 400:
            raise AisongMakerError(f"Upload audio gagal ({put.status_code})", put.status_code, put.text)
        return {"url": public_url, "signedUrl": signed_url}

    async def create_song_cover(self, url, voice_model, voice_model_key, title="Untitled",
                                img_url="", fee=10, channel_id=11):
        if not url: raise AisongMakerError("url audio wajib diisi", 400)
        if not voice_model or not voice_model_key:
            raise AisongMakerError("voiceModel dan voiceModelKey wajib diisi", 400)
        endpoint = "/api/song-cover-l" if int(channel_id) == 11 else "/api/song-cover"
        res = await self.request(endpoint, "POST", {
            "isCustomVoiceModel": False, "isUrlLink": False, "url": url, "urlLink": "",
            "voiceModel": voice_model, "voiceModelKey": voice_model_key,
            "title": title, "imgUrl": img_url, "fee": fee,
        }, {"Referer": f"{BASE_URL}/ai-song-cover-generator"})
        return _unwrap(res)

    async def get_song_cover(self, cover_id, channel_id=11):
        if not cover_id: raise AisongMakerError("id cover wajib diisi", 400)
        endpoint = "/api/song-cover-l" if int(channel_id) == 11 else "/api/song-cover"
        return _unwrap(await self.request(
            f"{endpoint}/{quote(str(cover_id), safe='')}",
            headers={"Referer": f"{BASE_URL}/tools/ai-song-cover"},
        ))

    async def wait_for_song_cover(self, cover_id, interval_ms=3000, timeout_ms=300000,
                                  on_progress=None, channel_id=11):
        deadline = time.monotonic() + timeout_ms / 1000
        while True:
            data = await self.get_song_cover(cover_id, channel_id)
            if on_progress:
                result = on_progress(data)
                if asyncio.iscoroutine(result): await result
            if _finished(data): return data
            if _failed(data):
                raise AisongMakerError(str(data.get("error") or data.get("message") or "Song cover gagal"), 422, data)
            if time.monotonic() >= deadline:
                raise AisongMakerError("Timeout menunggu song cover selesai", 408, data)
            await asyncio.sleep(interval_ms / 1000)

    async def generate_song_cover(self, audio, voice, file_name="audio.mp3", file_type="audio/mpeg",
                                  title="Untitled", fee=10, interval_ms=3000, timeout_ms=300000,
                                  on_progress=None):
        if not isinstance(voice, dict) or not voice.get("id") or not voice.get("key"):
            raise AisongMakerError("Data model suara tidak lengkap", 400, voice)
        uploaded = await self.upload_song_audio(audio, file_name, file_type)
        channel_id = voice.get("channel_id", 11)
        created = await self.create_song_cover(
            uploaded["url"], voice["id"], voice["key"], title, voice.get("img") or "", fee, channel_id
        )
        cover_id = extract_id(created)
        if not cover_id:
            raise AisongMakerError("Respons tidak berisi id cover", 502, created)
        data = await self.wait_for_song_cover(cover_id, interval_ms, timeout_ms, on_progress, channel_id)
        return {**data, "id": cover_id} if isinstance(data, dict) else {"data": data, "id": cover_id}

    async def get_user(self):
        return await self.request(f"{SUPABASE_URL}/auth/v1/user", headers={
            "apikey": self.anon_key, "accept": "*/*", "x-supabase-api-version": "2024-01-01"
        })

    async def get_profile(self):
        uid = self.user_id
        if not uid: raise AisongMakerError("userId tidak ditemukan di token", 401)
        return await self._supabase(
            f"/rest/v1/profiles?select=*&id=eq.{uid}",
            {"accept": "application/vnd.pgrst.object+json", "accept-profile": "public"},
        )

    async def get_song_by_id(self, song_id):
        return await self._supabase(
            f"/rest/v1/songs?select=*&id=eq.{quote(str(song_id), safe='')}"
        )

    async def get_songs(self, limit=20, offset=0, statuses=("succeeded", "ready")):
        uid = self.user_id
        if not uid: raise AisongMakerError("userId tidak ditemukan di token", 401)
        status_list = quote(",".join(statuses), safe=",")
        return await self._supabase(
            f"/rest/v1/songs?select=*&user_id=eq.{uid}&status=in.({status_list})"
            f"&order=created_at.desc&offset={offset}&limit={limit}",
            {"accept-profile": "public"},
        )

    # Compatibility aliases used by existing Python plugins.
    async def refresh(self): return await self.refresh_session()
    async def upload_audio(self, data, file_name="audio.mp3", file_type="audio/mpeg"):
        return (await self.upload_song_audio(data, file_name, file_type))["url"]
    async def create_cover(self, url, voice):
        return await self.create_song_cover(
            url, voice["id"], voice["key"], f"Cover {voice.get('title') or 'Untitled'}",
            voice.get("img") or "", 10, voice.get("channel_id", 11),
        )
    async def wait_cover(self, cover_id, voice, on_progress=None):
        return await self.wait_for_song_cover(cover_id, on_progress=on_progress,
                                              channel_id=voice.get("channel_id", 11))


client = AisongMakerClient()

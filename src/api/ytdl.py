"""
Sumber      : https://whatsapp.com/channel/0029Vb9noMi1dAwBYFjvAx26
Dibuat oleh : Fauzan
Nomor       : 6285933887116 (https://wa.me/6285933887116)

Jangan hapus atau ubah watermark di atas, atau script ini otomatis tidak berjalan.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import re
import sys
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen

META = {
    "name": "ytdl",
    "description": "Scraper YouTube Downloader & Search versi Python (pure Python 3 stdlib, tanpa cookies, tanpa API key, tanpa pip install): direct Innertube ANDROID_VR + fallback Clipto",
    "author": "Fauzan",
    "contact": "6285933887116",
    "source": "https://whatsapp.com/channel/0029Vb9noMi1dAwBYFjvAx26",
}

_SIG_TAG = "25e28b3844618c4d"
_SELF_PATH = Path(__file__).resolve()

HTTP_TIMEOUT = 25
DOWNLOAD_TIMEOUT = 60
DEFAULT_MAX_BYTES = 100 * 1024 * 1024
DEFAULT_CHUNK_SIZE = 512 * 1024
DEFAULT_CONCURRENCY = 4

WEB_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
VR_UA = "com.google.android.apps.youtube.vr.oculus/1.60.19 (Linux; U; Android 12L; eureka-user Build/SQ3A.220605.009.A1) gzip"
VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


def _read_wm_state() -> tuple[bool, bytes]:
    try:
        head = _SELF_PATH.read_text(encoding="utf-8").replace("\r\n", "\n")[:600]

        def pick(pattern: str) -> str:
            m = re.search(pattern, head, re.IGNORECASE)
            return m.group(1).strip() if m else ""

        payload = "|".join([
            pick(r"Sumber\s*:\s*(\S+)"),
            pick(r"Dibuat\s+oleh\s*:\s*([^\n\r*]+)"),
            pick(r"Nomor\s*:\s*(\d+)"),
            str(META.get("source", "")).strip(),
            str(META.get("author", "")).strip(),
            str(META.get("contact", "")).strip(),
        ])
        key = hashlib.sha256(payload.encode("utf-8")).digest()
        tag = hashlib.sha256(key).digest()[:8].hex()
        return tag == _SIG_TAG, key
    except Exception:
        return False, bytes(32)


def _unlock_origin(hex_str: str) -> tuple[bool, str]:
    ok, key = _read_wm_state()
    raw = bytes.fromhex(hex_str)
    out = bytes(b ^ key[i % len(key)] for i, b in enumerate(raw))
    return ok, out.decode("utf-8", errors="ignore")


_YT_OK, YT_BASE_URL = _unlock_origin("b0e7e21254962f9b0996c2e22efdb29b7ef458f2ac1523")
_CLIPTO_OK, CLIPTO_BASE_URL = _unlock_origin("b0e7e21254962f9b0996c2e234feae9f7ff913bfa017")
_PIPED_OK, PIPED_BASE_URL = _unlock_origin("b0e7e21254962f9b1f91dce227fbb78a6fb84daea60c2f621034d180954ebcba")


def _verify_wm() -> None:
    ok, _ = _read_wm_state()
    if (
        not _YT_OK
        or not _CLIPTO_OK
        or not _PIPED_OK
        or not ok
        or not YT_BASE_URL.startswith("https://")
        or not CLIPTO_BASE_URL.startswith("https://")
        or not PIPED_BASE_URL.startswith("https://")
    ):
        raise RuntimeError("Watermark script diubah atau dihapus. Script tidak dapat dijalankan.")


def _is_http_url(value: Any) -> bool:
    return isinstance(value, str) and bool(re.match(r"^https?://\S+", value.strip(), re.IGNORECASE))


def _to_int(value: Any, fallback: int = 0) -> int:
    try:
        n = int(float(value))
        return n if n >= 0 else fallback
    except Exception:
        return fallback


def _http_json(url: str, payload: dict[str, Any] | None, headers: dict[str, str], timeout: int = HTTP_TIMEOUT, method: str = "POST") -> Any:
    _verify_wm()
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = Request(url, data=body, headers=headers, method=method)
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw)
    except HTTPError as err:
        detail = ""
        try:
            detail = err.read().decode("utf-8", errors="ignore")[:200]
        except Exception:
            pass
        raise RuntimeError(f"HTTP {err.code}: {detail or err.reason}") from err
    except URLError as err:
        raise RuntimeError(f"Network error: {err.reason}") from err


def _parse_mime(raw: str = "") -> tuple[str, str | None]:
    parts = str(raw or "").strip().split(";")
    mime_type = parts[0].strip().lower() if parts else ""
    rest = ";".join(parts[1:])
    m = re.search(r'codecs="([^"]+)"', rest, re.IGNORECASE)
    return mime_type, (m.group(1) if m else None)


def _infer_ext(mime_type: str = "", raw_ext: str = "", media_type: str = "video", itag: int = 0) -> str:
    m = str(mime_type or "").lower()
    e = str(raw_ext or "").lower().lstrip(".")
    if media_type == "video" and itag in (18, 22):
        return "mp4"
    if "video/mp4" in m:
        return "mp4"
    if "video/webm" in m:
        return "webm"
    if "video/3gpp" in m:
        return "3gp"
    if "audio/mp4" in m:
        return "m4a"
    if "audio/webm" in m:
        return "webm"
    if "audio/mpeg" in m:
        return "mp3"
    if media_type == "video" and e == "m4a":
        return "mp4"
    if e:
        return e
    return "m4a" if media_type == "audio" else "mp4"


def _parse_quality_height(label: str = "", fallback: int = 0) -> int:
    if fallback > 0:
        return fallback
    m = re.search(r"(\d{3,4})p", str(label or ""), re.IGNORECASE)
    return int(m.group(1)) if m else 0


def _pick_best_thumbnail(thumbnails: Any, video_id: str = "") -> str | None:
    if isinstance(thumbnails, list):
        valid = [t for t in thumbnails if isinstance(t, dict) and _is_http_url(t.get("url"))]
        if valid:
            valid.sort(key=lambda t: _to_int(t.get("width")) * _to_int(t.get("height")), reverse=True)
            return valid[0]["url"]
    return f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg" if video_id else None


def _read_runs_text(obj: Any) -> str:
    if not obj:
        return ""
    if isinstance(obj, str):
        return obj.strip()
    if isinstance(obj, dict):
        if isinstance(obj.get("simpleText"), str):
            return obj["simpleText"].strip()
        if isinstance(obj.get("runs"), list):
            return "".join(str(r.get("text", "")) for r in obj["runs"] if isinstance(r, dict)).strip()
    return ""


def _parse_duration_text(text: str = "") -> int:
    parts = [p for p in str(text or "").strip().split(":") if p]
    if not parts:
        return 0
    total = 0
    for p in parts:
        if not p.isdigit():
            return 0
        total = total * 60 + int(p)
    return total


def parse_video_id(target: str) -> str | None:
    raw = str(target or "").strip()
    if not raw:
        return None
    if VIDEO_ID_RE.match(raw):
        return raw
    normalized = raw if re.match(r"^https?://", raw, re.IGNORECASE) else f"https://{raw}"
    try:
        u = urlparse(normalized)
        host = (u.hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        if host == "youtu.be":
            seg = u.path.lstrip("/").split("/")[0]
            return seg if VIDEO_ID_RE.match(seg) else None
        if host in ("youtube.com", "youtube-nocookie.com") or host.endswith(".youtube.com"):
            qs = parse_qs(u.query)
            v = (qs.get("v") or [""])[0]
            if VIDEO_ID_RE.match(v):
                return v
            segs = [s for s in u.path.split("/") if s]
            if len(segs) >= 2 and segs[0] in ("shorts", "embed", "live", "v", "e") and VIDEO_ID_RE.match(segs[1]):
                return segs[1]
    except Exception:
        return None
    return None


def _normalize_innertube_format(fmt: dict[str, Any], muxed: bool) -> dict[str, Any] | None:
    if not isinstance(fmt, dict) or not _is_http_url(fmt.get("url")):
        return None
    mime_type, codecs = _parse_mime(fmt.get("mimeType", ""))
    is_audio_only = mime_type.startswith("audio/")
    media_type = "audio" if is_audio_only else "video"
    itag = _to_int(fmt.get("itag"))
    height = _parse_quality_height(fmt.get("qualityLabel", ""), _to_int(fmt.get("height")))
    width = _to_int(fmt.get("width"))
    bitrate = _to_int(fmt.get("bitrate") or fmt.get("averageBitrate"))
    content_length = _to_int(fmt.get("contentLength"))
    has_audio = muxed or is_audio_only or bool(fmt.get("audioQuality") or fmt.get("audioChannels"))

    if is_audio_only:
        quality = f"{round(bitrate / 1000)}kbps" if bitrate else (fmt.get("audioQuality") or "audio")
    else:
        quality = fmt.get("qualityLabel") or (f"{height}p" if height else (fmt.get("quality") or "video"))

    return {
        "itag": itag or None,
        "type": media_type,
        "hasVideo": not is_audio_only,
        "hasAudio": has_audio,
        "muxed": (not is_audio_only) and has_audio,
        "quality": quality,
        "width": width or None,
        "height": height or None,
        "fps": _to_int(fmt.get("fps")) or None,
        "bitrate": bitrate or None,
        "audioBitrate": (round(bitrate / 1000) or None) if is_audio_only and bitrate else None,
        "audioQuality": fmt.get("audioQuality"),
        "mimeType": mime_type or ("audio/mp4" if media_type == "audio" else "video/mp4"),
        "codecs": codecs,
        "ext": _infer_ext(mime_type, "", media_type, itag),
        "size": content_length or None,
        "url": fmt["url"],
    }


def _normalize_clipto_media(media: dict[str, Any]) -> dict[str, Any] | None:
    if not isinstance(media, dict) or not _is_http_url(media.get("url")):
        return None
    raw_type = str(media.get("type", "")).lower()
    mime_type, codecs = _parse_mime(media.get("mimeType", ""))
    is_audio_only = raw_type == "audio" or mime_type.startswith("audio/")
    media_type = "audio" if is_audio_only else "video"
    itag = _to_int(media.get("itag") or media.get("formatId"))
    height = _parse_quality_height(media.get("quality", ""), _to_int(media.get("height")))
    bitrate = _to_int(media.get("bitrate"))
    content_length = _to_int(media.get("contentLength") or media.get("size"))
    has_audio = is_audio_only or bool(media.get("is_audio") or media.get("audioQuality") or itag in (18, 22))

    return {
        "itag": itag or None,
        "type": media_type,
        "hasVideo": not is_audio_only,
        "hasAudio": has_audio,
        "muxed": (not is_audio_only) and has_audio,
        "quality": media.get("quality") or (f"{height}p" if height else (f"{round(bitrate / 1000)}kbps" if bitrate else media_type)),
        "width": _to_int(media.get("width")) or None,
        "height": height or None,
        "fps": _to_int(media.get("fps")) or None,
        "bitrate": bitrate or None,
        "audioBitrate": (round(bitrate / 1000) or None) if is_audio_only and bitrate else None,
        "audioQuality": media.get("audioQuality"),
        "mimeType": mime_type or ("audio/mp4" if media_type == "audio" else "video/mp4"),
        "codecs": codecs,
        "ext": _infer_ext(mime_type, str(media.get("ext", "")), media_type, itag),
        "size": content_length or None,
        "url": media["url"],
    }


def _build_info_result(
    *,
    provider: str,
    video_id: str,
    title: str,
    author: str,
    channel_id: str | None,
    duration_seconds: Any,
    views: Any,
    thumbnail: str | None,
    description: str,
    keywords: list[str],
    is_live: bool,
    formats: list[dict[str, Any]],
) -> dict[str, Any]:
    muxed = sorted(
        [f for f in formats if f["muxed"]],
        key=lambda f: (f["height"] or 0, f["bitrate"] or 0),
        reverse=True,
    )
    videos = sorted(
        [f for f in formats if f["hasVideo"]],
        key=lambda f: (f["height"] or 0, f["fps"] or 0, f["bitrate"] or 0),
        reverse=True,
    )
    audios = sorted(
        [f for f in formats if f["type"] == "audio"],
        key=lambda f: (1 if f["ext"] == "m4a" else 0, f["bitrate"] or 0),
        reverse=True,
    )

    return {
        "provider": provider,
        "videoId": video_id,
        "url": f"{YT_BASE_URL}/watch?v={video_id}",
        "title": title or "",
        "author": author or "",
        "channelId": channel_id,
        "durationSeconds": _to_int(duration_seconds),
        "views": _to_int(views),
        "isLive": bool(is_live),
        "thumbnail": thumbnail or f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
        "description": description or "",
        "keywords": keywords if isinstance(keywords, list) else [],
        "bestMuxed": muxed[0] if muxed else None,
        "bestVideo": videos[0] if videos else None,
        "bestAudio": audios[0] if audios else None,
        "muxed": muxed,
        "videos": videos,
        "audios": audios,
    }


def _fetch_innertube_player(video_id: str, hl: str = "en", gl: str = "US") -> dict[str, Any]:
    data = _http_json(
        f"{YT_BASE_URL}/youtubei/v1/player?prettyPrint=false",
        {
            "context": {
                "client": {
                    "clientName": "ANDROID_VR",
                    "clientVersion": "1.60.19",
                    "deviceMake": "Oculus",
                    "deviceModel": "Quest 3",
                    "androidSdkVersion": 32,
                    "osName": "Android",
                    "osVersion": "12L",
                    "hl": hl,
                    "gl": gl,
                }
            },
            "videoId": video_id,
        },
        {
            "Content-Type": "application/json",
            "User-Agent": VR_UA,
        },
    )

    status = (data.get("playabilityStatus") or {}).get("status")
    if status != "OK":
        reason = (data.get("playabilityStatus") or {}).get("reason") or status or "Video tidak dapat diputar"
        raise RuntimeError(f"Innertube: {reason}")

    sd = data.get("streamingData") or {}
    formats: list[dict[str, Any]] = []
    for raw in sd.get("formats") or []:
        item = _normalize_innertube_format(raw, True)
        if item:
            formats.append(item)
    for raw in sd.get("adaptiveFormats") or []:
        item = _normalize_innertube_format(raw, False)
        if item:
            formats.append(item)

    if not formats:
        raise RuntimeError("Innertube: stream direct URL kosong")

    vd = data.get("videoDetails") or {}
    return _build_info_result(
        provider="innertube",
        video_id=vd.get("videoId") or video_id,
        title=vd.get("title") or "",
        author=vd.get("author") or "",
        channel_id=vd.get("channelId"),
        duration_seconds=vd.get("lengthSeconds"),
        views=vd.get("viewCount"),
        is_live=bool(vd.get("isLiveContent")),
        thumbnail=_pick_best_thumbnail((vd.get("thumbnail") or {}).get("thumbnails"), video_id),
        description=vd.get("shortDescription") or "",
        keywords=vd.get("keywords") or [],
        formats=formats,
    )


def _fetch_clipto_player(video_id: str) -> dict[str, Any]:
    target_url = f"{YT_BASE_URL}/watch?v={video_id}"
    last_err: Exception | None = None
    data: dict[str, Any] = {}

    for attempt in range(2):
        try:
            data = _http_json(
                f"{CLIPTO_BASE_URL}/api/youtube",
                {"url": target_url},
                {
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "User-Agent": WEB_UA,
                    "Origin": CLIPTO_BASE_URL,
                    "Referer": f"{CLIPTO_BASE_URL}/media-downloader/youtube-downloader",
                },
            )
            if data.get("success") and isinstance(data.get("medias"), list) and data["medias"]:
                last_err = None
                break
            last_err = RuntimeError(data.get("message") or data.get("error") or "Clipto: respon media kosong")
        except Exception as err:
            last_err = err
        if attempt == 0:
            time.sleep(0.6)

    if last_err is not None:
        raise last_err

    formats = [m for m in (_normalize_clipto_media(x) for x in data["medias"]) if m]
    if not formats:
        raise RuntimeError("Clipto: tidak ada URL media valid")

    thumb = data.get("thumbnail") if _is_http_url(data.get("thumbnail")) else f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
    return _build_info_result(
        provider="clipto",
        video_id=video_id,
        title=str(data.get("title") or ""),
        author=str(data.get("author") or ""),
        channel_id=None,
        duration_seconds=data.get("duration"),
        views=0,
        is_live=False,
        thumbnail=thumb,
        description="",
        keywords=[],
        formats=formats,
    )


def _format_duration_seconds(sec: int = 0) -> str:
    total = _to_int(sec)
    if not total:
        return ""
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    return f"{h}:{m:02d}:{s:02d}" if h > 0 else f"{m}:{s:02d}"


def _extract_innertube_search_items(data: dict[str, Any], max_items: int) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    contents = data.get("contents") or {}
    sections.extend((contents.get("sectionListRenderer") or {}).get("contents") or [])
    sections.extend(
        contents.get("twoColumnSearchResultsRenderer", {})
        .get("primaryContents", {})
        .get("sectionListRenderer", {})
        .get("contents", [])
    )

    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for section in sections:
        entries = (section.get("itemSectionRenderer") or {}).get("contents") or []
        for entry in entries:
            v = entry.get("compactVideoRenderer") or entry.get("videoRenderer")
            if not isinstance(v, dict):
                continue
            vid = str(v.get("videoId") or "")
            if not VIDEO_ID_RE.match(vid) or vid in seen:
                continue
            seen.add(vid)
            duration_text = _read_runs_text(v.get("lengthText"))
            if not duration_text and any(
                "LIVE" in str((b.get("metadataBadgeRenderer") or {}).get("label", "")).upper()
                for b in (v.get("badges") or [])
                if isinstance(b, dict)
            ):
                duration_text = "LIVE"
            author_runs = (
                (v.get("ownerText") or v.get("longBylineText") or v.get("shortBylineText") or {}).get("runs") or []
            )
            channel_id = None
            if author_runs and isinstance(author_runs[0], dict):
                channel_id = (
                    author_runs[0].get("navigationEndpoint", {})
                    .get("browseEndpoint", {})
                    .get("browseId")
                )
            results.append({
                "videoId": vid,
                "url": f"{YT_BASE_URL}/watch?v={vid}",
                "title": _read_runs_text(v.get("title")),
                "author": _read_runs_text(v.get("ownerText"))
                or _read_runs_text(v.get("longBylineText"))
                or _read_runs_text(v.get("shortBylineText")),
                "channelId": channel_id,
                "durationText": duration_text,
                "durationSeconds": _parse_duration_text(duration_text),
                "viewsText": _read_runs_text(v.get("viewCountText")) or _read_runs_text(v.get("shortViewCountText")),
                "publishedText": _read_runs_text(v.get("publishedTimeText")),
                "thumbnail": _pick_best_thumbnail((v.get("thumbnail") or {}).get("thumbnails"), vid),
            })
            if len(results) >= max_items:
                return results
    return results


def _search_innertube_vr(q: str, max_items: int, hl: str = "en", gl: str = "US") -> list[dict[str, Any]]:
    data = _http_json(
        f"{YT_BASE_URL}/youtubei/v1/search?prettyPrint=false",
        {
            "context": {
                "client": {
                    "clientName": "ANDROID_VR",
                    "clientVersion": "1.60.19",
                    "deviceMake": "Oculus",
                    "deviceModel": "Quest 3",
                    "androidSdkVersion": 32,
                    "osName": "Android",
                    "osVersion": "12L",
                    "hl": hl,
                    "gl": gl,
                }
            },
            "query": q,
        },
        {"Content-Type": "application/json", "User-Agent": VR_UA},
    )
    items = _extract_innertube_search_items(data, max_items)
    if not items:
        raise RuntimeError("Innertube VR search kosong")
    return items


def _search_innertube_web(q: str, max_items: int, hl: str = "en", gl: str = "US") -> list[dict[str, Any]]:
    data = _http_json(
        f"{YT_BASE_URL}/youtubei/v1/search?prettyPrint=false",
        {
            "context": {
                "client": {
                    "clientName": "WEB",
                    "clientVersion": "2.20250101.00.00",
                    "hl": hl,
                    "gl": gl,
                }
            },
            "query": q,
        },
        {"Content-Type": "application/json", "User-Agent": WEB_UA},
    )
    items = _extract_innertube_search_items(data, max_items)
    if not items:
        raise RuntimeError("Innertube WEB search kosong")
    return items


def _search_piped(q: str, max_items: int) -> list[dict[str, Any]]:
    qs = urlencode({"q": q, "filter": "videos"})
    data = _http_json(
        f"{PIPED_BASE_URL}/search?{qs}",
        None,
        {"Accept": "application/json", "User-Agent": WEB_UA},
        method="GET",
    )
    raw = data.get("items") if isinstance(data, dict) else []
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        vid = parse_video_id(f"{YT_BASE_URL}{item.get('url') or ''}")
        if not vid or vid in seen:
            continue
        seen.add(vid)
        dur = _to_int(item.get("duration"))
        ch_match = re.search(r"/channel/([A-Za-z0-9_-]+)", str(item.get("uploaderUrl") or ""))
        views_raw = item.get("views")
        views_text = f"{_to_int(views_raw):,} views" if isinstance(views_raw, (int, float)) and views_raw >= 0 else ""
        results.append({
            "videoId": vid,
            "url": f"{YT_BASE_URL}/watch?v={vid}",
            "title": str(item.get("title") or "").strip(),
            "author": str(item.get("uploaderName") or "").strip(),
            "channelId": ch_match.group(1) if ch_match else None,
            "durationText": _format_duration_seconds(dur) if dur > 0 else ("LIVE" if item.get("duration") == -1 else ""),
            "durationSeconds": dur,
            "viewsText": views_text,
            "publishedText": str(item.get("uploadedDate") or "").strip(),
            "thumbnail": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
        })
        if len(results) >= max_items:
            break
    if not results:
        raise RuntimeError("Piped search kosong")
    return results


def search_youtube(query: str, limit: int = 10, hl: str = "en", gl: str = "US", provider: str = "auto") -> list[dict[str, Any]]:
    q = str(query or "").strip()
    if not q:
        raise ValueError("Query pencarian YouTube wajib diisi.")
    max_items = max(1, min(30, _to_int(limit, 10)))
    mode = str(provider or "auto").lower()

    if mode in ("vr", "innertube"):
        return _search_innertube_vr(q, max_items, hl=hl, gl=gl)
    if mode == "web":
        return _search_innertube_web(q, max_items, hl=hl, gl=gl)
    if mode == "piped":
        return _search_piped(q, max_items)

    errors: list[str] = []
    for name, fn in (
        ("innertube_vr", lambda: _search_innertube_vr(q, max_items, hl=hl, gl=gl)),
        ("innertube_web", lambda: _search_innertube_web(q, max_items, hl=hl, gl=gl)),
        ("piped", lambda: _search_piped(q, max_items)),
    ):
        try:
            return fn()
        except Exception as err:
            errors.append(f"{name}: {err}")

    raise RuntimeError(f"Gagal mencari YouTube ({' | '.join(errors)})")


def get_info(target: str, provider: str = "auto", hl: str = "en", gl: str = "US") -> dict[str, Any]:
    video_id = parse_video_id(target)
    if not video_id:
        raise ValueError(f"URL atau ID video YouTube tidak valid: {target}")

    mode = str(provider or "auto").lower()
    if mode == "innertube":
        return _fetch_innertube_player(video_id, hl=hl, gl=gl)
    if mode == "clipto":
        return _fetch_clipto_player(video_id)

    errors: list[str] = []
    for name, fn in (
        ("innertube", lambda: _fetch_innertube_player(video_id, hl=hl, gl=gl)),
        ("clipto", lambda: _fetch_clipto_player(video_id)),
    ):
        try:
            return fn()
        except Exception as err:
            errors.append(f"{name}: {err}")

    raise RuntimeError(f"Gagal mengambil info YouTube ({' | '.join(errors)})")


def pick_format(
    info: dict[str, Any],
    media_type: str = "audio",
    quality: str = "best",
    ext: str | None = None,
    muxed_only: bool = False,
) -> dict[str, Any]:
    if not isinstance(info, dict):
        raise ValueError("Data info video tidak valid.")

    want_type = str(media_type or "audio").lower()
    want_ext = str(ext).lower().lstrip(".") if ext else None

    if want_type == "audio":
        pool = list(info.get("audios") or [])
    else:
        pool = list(info.get("muxed") or []) if muxed_only else list(info.get("videos") or [])
        if not pool and muxed_only:
            pool = list(info.get("videos") or [])

    if want_ext:
        by_ext = [f for f in pool if f.get("ext") == want_ext]
        if by_ext:
            pool = by_ext

    if not pool:
        raise RuntimeError(f"Format {want_type} tidak tersedia untuk video ini.")

    q = str(quality or "best").strip().lower()
    if q in ("best", "highest"):
        return pool[0]
    if q in ("lowest", "worst"):
        return pool[-1]

    digits = re.sub(r"[^\d]", "", q)
    if digits:
        target_num = int(digits)
        if want_type == "audio":
            return min(pool, key=lambda f: abs((f.get("audioBitrate") or 0) - target_num))
        exact = next((f for f in pool if f.get("height") == target_num), None)
        if exact:
            return exact
        lower_or_eq = [f for f in pool if (f.get("height") or 0) <= target_num]
        if lower_or_eq:
            return lower_or_eq[0]

    return pool[0]


def download_bytes(
    url: str,
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    concurrency: int = DEFAULT_CONCURRENCY,
    expected_length: int = 0,
) -> dict[str, Any]:
    _verify_wm()
    if not _is_http_url(url):
        raise ValueError("URL download tidak valid.")

    limit_bytes = max(1024, _to_int(max_bytes, DEFAULT_MAX_BYTES))
    step_bytes = max(64 * 1024, _to_int(chunk_size, DEFAULT_CHUNK_SIZE))
    workers = max(1, min(8, _to_int(concurrency, DEFAULT_CONCURRENCY)))

    total = _to_int(expected_length)
    probe_req = Request(url, headers={"User-Agent": WEB_UA, "Accept": "*/*", "Range": "bytes=0-1023"})
    with urlopen(probe_req, timeout=DOWNLOAD_TIMEOUT) as resp:
        status = getattr(resp, "status", 200)
        mime_type = str(resp.headers.get("Content-Type", "")).split(";")[0].strip().lower()
        cr = str(resp.headers.get("Content-Range", ""))
        probe_data = resp.read()
        if status == 200:
            if len(probe_data) > limit_bytes:
                raise RuntimeError(f"Ukuran file melebihi batas ({len(probe_data) / 1024 / 1024:.2f} MB)")
            return {"data": probe_data, "mimeType": mime_type, "size": len(probe_data)}
        m = re.search(r"/(\d+)$", cr)
        if m:
            total = _to_int(m.group(1), total)
        elif not total:
            total = _to_int(resp.headers.get("Content-Length"))

    if not total:
        full_req = Request(url, headers={"User-Agent": WEB_UA, "Accept": "*/*"})
        with urlopen(full_req, timeout=DOWNLOAD_TIMEOUT) as resp:
            raw = resp.read(limit_bytes + 1)
            if len(raw) > limit_bytes:
                raise RuntimeError(f"Ukuran file melebihi batas ({limit_bytes / 1024 / 1024:.2f} MB)")
            ct = str(resp.headers.get("Content-Type", mime_type)).split(";")[0].strip().lower()
            return {"data": raw, "mimeType": ct, "size": len(raw)}

    if total > limit_bytes:
        raise RuntimeError(f"Ukuran file terlalu besar ({total / 1024 / 1024:.2f} MB > {limit_bytes / 1024 / 1024:.2f} MB)")

    ranges = [(start, min(total - 1, start + step_bytes - 1)) for start in range(0, total, step_bytes)]
    parts: list[bytes] = [b""] * len(ranges)

    def fetch_chunk(idx: int, start: int, end: int) -> tuple[int, bytes]:
        last_err: Exception | None = None
        for _ in range(3):
            try:
                req = Request(url, headers={"User-Agent": WEB_UA, "Accept": "*/*", "Range": f"bytes={start}-{end}"})
                with urlopen(req, timeout=DOWNLOAD_TIMEOUT) as resp:
                    return idx, resp.read()
            except Exception as err:
                last_err = err
        raise last_err or RuntimeError("Chunk download gagal")

    with ThreadPoolExecutor(max_workers=min(workers, len(ranges))) as pool:
        futures = [pool.submit(fetch_chunk, i, s, e) for i, (s, e) in enumerate(ranges)]
        for fut in as_completed(futures):
            idx, chunk = fut.result()
            parts[idx] = chunk

    data = b"".join(parts)
    return {"data": data, "mimeType": mime_type, "size": len(data)}


def download_media(
    target: str | dict[str, Any],
    *,
    media_type: str = "audio",
    quality: str = "best",
    ext: str | None = None,
    muxed_only: bool = False,
    provider: str = "auto",
    max_bytes: int = DEFAULT_MAX_BYTES,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    concurrency: int = DEFAULT_CONCURRENCY,
) -> dict[str, Any]:
    info = target if isinstance(target, dict) and target.get("videoId") else get_info(str(target), provider=provider)
    fmt = pick_format(info, media_type=media_type, quality=quality, ext=ext, muxed_only=muxed_only)
    dl = download_bytes(
        fmt["url"],
        max_bytes=max_bytes,
        chunk_size=chunk_size,
        concurrency=concurrency,
        expected_length=fmt.get("size") or 0,
    )
    return {
        "provider": info["provider"],
        "videoId": info["videoId"],
        "url": info["url"],
        "title": info["title"],
        "author": info["author"],
        "durationSeconds": info["durationSeconds"],
        "thumbnail": info["thumbnail"],
        "format": fmt,
        "mimeType": dl["mimeType"] or fmt["mimeType"],
        "ext": fmt["ext"],
        "size": dl["size"],
        "data": dl["data"],
    }


def download_audio(target: str | dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    kwargs.setdefault("ext", "m4a")
    return download_media(target, media_type="audio", **kwargs)


def download_video(target: str | dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    kwargs.setdefault("muxed_only", True)
    return download_media(target, media_type="video", **kwargs)


def download_file(target: str | dict[str, Any], out_path: str | Path | None = None, **kwargs: Any) -> dict[str, Any]:
    res = download_media(target, **kwargs)
    if out_path:
        dest = Path(out_path).expanduser().resolve()
        if dest.exists() and dest.is_dir():
            dest = dest / f"{res['videoId']}.{res['ext']}"
        elif not dest.suffix:
            dest = dest.with_suffix(f".{res['ext']}")
    else:
        dest = Path(f"{res['videoId']}.{res['ext']}").resolve()

    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(res["data"])
    out = dict(res)
    out.pop("data", None)
    out["filePath"] = str(dest)
    return out


def _cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="YouTube Downloader & Search tanpa cookies (pure Python stdlib)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_info = sub.add_parser("info", help="Ambil metadata & daftar format video/audio")
    p_info.add_argument("target", help="URL atau ID video YouTube")
    p_info.add_argument("--provider", default="auto", choices=["auto", "innertube", "clipto"])

    p_search = sub.add_parser("search", help="Cari video YouTube")
    p_search.add_argument("query", nargs="+", help="Kata kunci pencarian")
    p_search.add_argument("--limit", type=int, default=10)

    p_dl = sub.add_parser("download", help="Download audio/video ke file")
    p_dl.add_argument("target", help="URL atau ID video YouTube")
    p_dl.add_argument("--type", dest="media_type", default="audio", choices=["audio", "video"])
    p_dl.add_argument("--quality", default="best", help="best, lowest, 720p, 360p, 128kbps")
    p_dl.add_argument("--ext", default=None, help="m4a, mp4, webm")
    p_dl.add_argument("--adaptive", action="store_true", help="Izinkan video-only HD (tanpa audio)")
    p_dl.add_argument("--provider", default="auto", choices=["auto", "innertube", "clipto"])
    p_dl.add_argument("--out", default=None, help="Path file output atau folder")

    args = parser.parse_args(argv)

    if args.command == "search":
        q = " ".join(args.query).strip()
        items = search_youtube(q, limit=args.limit)
        print(json.dumps({"count": len(items), "results": items}, indent=2, ensure_ascii=False))
        return 0

    if args.command == "download":
        res = download_file(
            args.target,
            args.out,
            media_type=args.media_type,
            quality=args.quality,
            ext=args.ext,
            muxed_only=(args.media_type == "video" and not args.adaptive),
            provider=args.provider,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    info = get_info(args.target, provider=args.provider)
    summary = {
        "provider": info["provider"],
        "videoId": info["videoId"],
        "title": info["title"],
        "author": info["author"],
        "durationSeconds": info["durationSeconds"],
        "views": info["views"],
        "thumbnail": info["thumbnail"],
        "bestMuxed": info["bestMuxed"],
        "bestVideo": info["bestVideo"],
        "bestAudio": info["bestAudio"],
        "counts": {
            "muxed": len(info["muxed"]),
            "videos": len(info["videos"]),
            "audios": len(info["audios"]),
        },
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(_cli())
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)

from __future__ import annotations

import asyncio
import importlib.util
import io
import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _load_module(name: str, relative: str):
    path = ROOT / relative
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


speechma = _load_module("_parity_speechma", "src/api/speechma.py")
youtube = _load_module("_parity_youtube", "src/api/youtube.py")


def test_speechma_captcha_image_preprocessing():
    image = Image.new("RGB", (180, 55), "white")
    output = io.BytesIO()
    image.save(output, format="PNG")
    variants = speechma._image_variants(output.getvalue())
    assert [name for name, _ in variants] == [
        "threshold-140", "threshold-110", "threshold-170", "sharpen", "negate-threshold", "original"
    ]
    assert all(isinstance(data, bytes) and data for _, data in variants)


def test_speechma_captcha_falls_back_to_2captcha(monkeypatch):
    async def fail_ocr(_):
        raise RuntimeError("OCR unavailable")

    async def solve_remote(_):
        return "12345"

    monkeypatch.setattr(speechma, "_captcha_key", lambda: "test-key")
    monkeypatch.setattr(speechma, "solve_with_tesseract", fail_ocr)
    monkeypatch.setattr(speechma, "solve_with_2captcha", solve_remote)
    assert asyncio.run(speechma.solve_captcha("data:image/png;base64,AA==")) == "12345"


def test_speechma_job_flow_returns_audio(monkeypatch):
    async def captcha(_):
        return {"img": "encoded", "token": "token"}

    async def solve(_):
        return "12345"

    async def validate(_, code, token):
        assert code == "12345" and token == "token"
        return "captcha-pass"

    async def create(_, text, voice, passed):
        assert text == "hello" and voice
        assert passed == "captcha-pass"
        return {"audio": b"audio-bytes"}

    monkeypatch.setattr(speechma, "fetch_captcha", captcha)
    monkeypatch.setattr(speechma, "solve_captcha", solve)
    monkeypatch.setattr(speechma, "validate_captcha", validate)
    monkeypatch.setattr(speechma, "create_tts_job", create)
    monkeypatch.setattr(speechma, "is_blocked", lambda: False)
    assert asyncio.run(speechma.synthesize("hello")) == b"audio-bytes"


def test_youtube_html_search_fallback_and_result_shape(monkeypatch):
    async def fail_html(_):
        raise RuntimeError("YouTube HTML changed")

    async def fallback(_, limit=5):
        return [{
            "id": "abcdefghijk",
            "url": "https://www.youtube.com/watch?v=abcdefghijk",
            "title": "Demo song",
            "author": "Demo channel",
            "duration": "1:23",
            "thumbnail": "https://img.test/thumb.jpg",
            "views": 123,
        }]

    monkeypatch.setattr(youtube, "youtube_html_search", fail_html)
    monkeypatch.setattr(youtube, "_yt_dlp_search", fallback)

    async def run():
        meta = await youtube.resolve_video_meta("demo song")
        results = await youtube.youtube_search("demo song")
        assert meta["id"] == "abcdefghijk"
        assert results[0] == {
            "title": "Demo song",
            "url": "https://www.youtube.com/watch?v=abcdefghijk",
            "timestamp": "1:23",
            "views": 123,
            "author": "Demo channel",
            "thumbnail": "https://img.test/thumb.jpg",
        }

    asyncio.run(run())


def test_youtube_play_python_plugin_contract(monkeypatch):
    async def resolve(_):
        return {"url": "https://youtu.be/abcdefghijk", "title": "Song", "author": "Artist", "duration": "2:00", "thumbnail": "thumb"}

    async def download(*args, **kwargs):
        return {"title": "Song", "thumbnail": "thumb", "data": b"mp3", "size": 3, "backend": "ytdownloaderhub"}

    monkeypatch.setattr(youtube, "resolve_video_meta", resolve)
    monkeypatch.setattr(youtube, "yt_download", download)
    result = asyncio.run(youtube.youtube_play("song"))
    assert result["data"] == b"mp3"
    assert result["channel"] == "Artist"
    assert result["source_video"] == "https://youtu.be/abcdefghijk"


def test_youtube_uses_ytdownloaderhub(monkeypatch):
    async def fake(url, fmt):
        return {"download_url": f"https://cdn.test/file.{fmt}", "backend": "ytdownloaderhub"}

    monkeypatch.setattr(youtube, "hub_download_link", fake)
    result = asyncio.run(youtube.get_download_link("https://youtu.be/abcdefghijk", "mp3"))
    assert result["backend"] == "ytdownloaderhub"

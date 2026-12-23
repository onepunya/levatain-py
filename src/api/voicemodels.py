"""Katalog model suara, data diambil persis dari versi JS (voicemodels.json)."""
import json
import re
from pathlib import Path

VOICE_MODELS: list[dict] = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))


def _norm(value) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def find_voice_model(query: str) -> dict | None:
    q = str(query or "").strip().lower()
    if not q:
        return None
    nq = _norm(q)
    for test in (
        lambda m: q in (m["id"].lower(), m["key"].lower()),
        lambda m: nq in (_norm(m["title"]), _norm(m["key"])),
        lambda m: _norm(m["title"]).startswith(nq) or nq in _norm(m["key"]),
        lambda m: nq in _norm(m["title"]),
    ):
        found = next((m for m in VOICE_MODELS if test(m)), None)
        if found:
            return found
    return None


def list_voice_models(query: str = "") -> list[dict]:
    q = str(query or "").strip().lower()
    if not q:
        return VOICE_MODELS
    nq = _norm(q)
    return [
        m
        for m in VOICE_MODELS
        if any(nq in _norm(m.get(key)) for key in ("title", "tag", "key")) or str(m.get("voice") or "").lower() == q
    ]

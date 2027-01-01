"""Balasan AI yang berisi blok kode dikirim sebagai kotak kode (rich response). Mode B."""

import base64
import json
import re
import uuid

from google.protobuf.json_format import ParseDict

from src.util.logger import logger
from src.wa.compat import Message
from src.wa.jid import jid_to_string, to_jid
from src.wa.rich import detect_device, supports_interactive

FENCE_RE = re.compile(r"```([\w+#.-]*)[ \t]*\n(.*?)(?:\n?```|\Z)", re.S)


def split_code(text: str) -> list[tuple[str, str, str]]:
    """[(jenis, bahasa, isi)], jenis = "text" atau "code"."""
    parts, last = [], 0
    for match in FENCE_RE.finditer(text):
        parts.append(("text", "", text[last:match.start()].strip()))
        parts.append(("code", match.group(1).lower() or "text", match.group(2)))
        last = match.end()
    parts.append(("text", "", text[last:].strip()))
    return [part for part in parts if part[2].strip()]


def _build_sections_and_submessages(parts: list[tuple[str, str, str]]):
    sections, submessages = [], []
    for kind, language, body in parts:
        if kind == "code":
            lang = language if language and language != "text" else ""
            primitive = {
                "__typename": "GenAICodeUXPrimitive",
                "language": lang,
                "code_blocks": [{"content": body, "type": "DEFAULT"}],
            }
            submessages.append({
                "messageType": "AI_RICH_RESPONSE_CODE",
                "codeMetadata": {
                    "codeLanguage": lang,
                    "codeBlocks": [{"highlightType": 0, "codeContent": body}],
                },
            })
        else:
            primitive = {"__typename": "GenAIMarkdownTextUXPrimitive", "text": body}
            submessages.append({
                "messageType": "AI_RICH_RESPONSE_TEXT",
                "messageText": body,
            })
        sections.append({
            "view_model": {
                "__typename": "GenAISingleLayoutViewModel",
                "primitive": primitive,
            }
        })
    return sections, submessages


def rich_code(parts: list[tuple[str, str, str]]) -> dict:
    """High-level content untuk stareys.send — Mode B (tanpa force_forwarded META_AI)."""
    sections, submessages = _build_sections_and_submessages(parts)
    return {
        "rich_response": {
            "sections": sections,
            "submessages": submessages,
            # Mode B: jangan force_forwarded supaya tidak memicu cek signature Meta
            "force_forwarded": False,
        }
    }


def build_code_message(parts: list[tuple[str, str, str]]) -> Message:
    """Full protobuf Message — Mode B (tanpa klaim META_AI)."""
    sections, submessages = _build_sections_and_submessages(parts)
    response_id = str(uuid.uuid4())
    unified = {
        "response_id": response_id,
        "sections": sections,
    }
    data = base64.b64encode(json.dumps(unified, separators=(",", ":")).encode()).decode()

    return ParseDict(
        {
            "messageContextInfo": {
                "deviceListMetadata": {},
                "deviceListMetadataVersion": 2,
                "botMetadata": {"botResponseId": response_id},
            },
            "botForwardedMessage": {
                "message": {
                    "richResponseMessage": {
                        "messageType": "AI_RICH_RESPONSE_TYPE_STANDARD",
                        "submessages": submessages,
                        "unifiedResponse": {"data": data},
                        # Mode B: sengaja kosong, tidak set isForwarded / forwardOrigin
                        "contextInfo": {
                            "expiration": 86400,
                        },
                    }
                }
            },
        },
        Message(),
    )


async def send_code_reply(sock, ctx, text: str) -> bool:
    """True kalau terkirim sebagai kotak kode; False = pakai balasan teks biasa."""
    parts = split_code(text)
    if not any(kind == "code" for kind, _, _ in parts):
        return False
    if not supports_interactive(detect_device(ctx.raw)):
        return False

    try:
        await sock.client.stareys.send(jid_to_string(ctx.chat), rich_code(parts))
        return True
    except Exception as exc:
        logger.warn(f"[codebox] stareys.send failed: {exc}")

    try:
        await sock.client.send_message(to_jid(ctx.chat), build_code_message(parts))
        return True
    except Exception as exc:
        logger.warn(f"[codebox] fallback send failed: {exc}")
        return False

import base64
import json
import uuid
from pathlib import Path

from google.protobuf.json_format import ParseDict
from src.wa.compat import Message

MAX_BYTES = 64 * 1024
GAMES = Path(__file__).parent / "games"


def build_webui(
    html: str,
    title: str = "WebUI",
    *,
    trusted_sources: list[str] | None = None,
) -> Message:
    """Mode B: rich HTML tanpa klaim META_AI / forwarded bot.

    Hanya mengirim payload GenAI HTML supaya view interaktif tetap muncul,
    tanpa forwardOrigin / forwardedAiBotMessageInfo yang memicu cek signature Meta.
    """
    response_id = str(uuid.uuid4())
    sources = list(trusted_sources) if trusted_sources is not None else []
    unified = {
        "response_id": response_id,
        "sections": [
            {
                "view_model": {
                    "__typename": "GenAISingleLayoutViewModel",
                    "primitive": {
                        "__typename": "GenAIaeacdsnwHtmlPrimitive",
                        "payload": html,
                        "trusted_sources": sources,
                    },
                }
            }
        ],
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
                        "submessages": [
                            {
                                "messageType": "AI_RICH_RESPONSE_TEXT",
                                "messageText": title or "WebUI",
                            }
                        ],
                        "unifiedResponse": {"data": data},
                        # Mode B: sengaja TIDAK set isForwarded / forwardOrigin / forwardedAiBotMessageInfo
                        "contextInfo": {
                            "expiration": 86400,
                        },
                    }
                }
            },
        },
        Message(),
    )


def game_html(game: str, player: str) -> str:
    safe = "".join(char for char in player if char not in "<>'\"\\`")[:20] or "Player"
    return (GAMES / f"{game}.html").read_text(encoding="utf-8").replace("__PLAYER__", safe)

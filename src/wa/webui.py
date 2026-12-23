import base64
import json
import uuid
from pathlib import Path

from google.protobuf.json_format import ParseDict
from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import Message

MAX_BYTES = 64 * 1024
BOT_JID = "867051314767696@bot"
GAMES = Path(__file__).parent / "games"


def build_webui(html: str, title: str = "WebUI") -> Message:
    response_id = str(uuid.uuid4())
    unified = {
        "response_id": response_id,
        "sections": [
            {
                "view_model": {
                    "primitive": {"__typename": "GenAIaeacdsnwHtmlPrimitive", "payload": html, "trusted_sources": []},
                    "__typename": "GenAISingleLayoutViewModel",
                }
            }
        ],
    }
    data = base64.b64encode(json.dumps(unified).encode()).decode()
    return ParseDict(
        {
            "messageContextInfo": {
                "deviceListMetadata": {},
                "deviceListMetadataVersion": 2,
                "botMetadata": {"botResponseID": response_id},
            },
            "botForwardedMessage": {
                "message": {
                    "richResponseMessage": {
                        "messageType": "AI_RICH_RESPONSE_TYPE_STANDARD",
                        "submessages": [{"messageType": "AI_RICH_RESPONSE_TEXT", "messageText": title}],
                        "unifiedResponse": {"data": data},
                        "contextInfo": {
                            "forwardingScore": 1,
                            "isForwarded": True,
                            "forwardedAiBotMessageInfo": {"botJID": BOT_JID},
                            "forwardOrigin": "META_AI",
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

import json
import re

from google.protobuf.json_format import ParseDict
from neonize.proto.waE2E.WAWebProtobufsE2E_pb2 import Message

from src.util.logger import logger
from src.util.utils import fetch_buffer
from src.wa.jid import to_jid

VIDEO_RE = re.compile(r"\.(mp4|mov|webm|gif)(\?.*)?$", re.I)


def detect_device(event) -> str:
    try:
        message_id = event.Info.ID or ""
    except Exception:
        message_id = ""
    if message_id.startswith("3A"):
        return "ios"
    if message_id.startswith("3E"):
        return "web"
    if len(message_id) > 21:
        return "android"
    return "android"


def supports_interactive(device: str) -> bool:
    return device == "android"


def device_label(device: str) -> str:
    if device == "ios":
        return "iPhone"
    if device == "android":
        return "Android"
    if device in ("web", "desktop"):
        return "WhatsApp Web"
    return "perangkat"


async def send_thumb_from_url(sock, jid, caption: str, quoted=None, thumb_url: str = ""):
    if thumb_url:
        try:
            data = await fetch_buffer(thumb_url, {"timeout": 15000})
            if VIDEO_RE.search(thumb_url):
                content = {"video": data, "gifPlayback": True, "caption": caption}
            else:
                content = {"image": data, "caption": caption}
            return await sock.send_message(jid, content, quoted=quoted)
        except Exception as exc:
            logger.debug(f"[thumb] {exc}")
    return await sock.send_message(jid, {"text": caption}, quoted=quoted)


async def send_category_menu(sock, jid, caption: str, sections: list, quoted=None, thumb_url: str = "", device: str = "", footer: str = ""):
    if supports_interactive(device) and sections:
        try:
            media = None
            if thumb_url:
                data = await fetch_buffer(thumb_url, {"timeout": 15000})
                if VIDEO_RE.search(thumb_url):
                    media = await sock.client.build_video_message(data, gifplayback=True)
                else:
                    media = await sock.client.build_image_message(data)
            return await _relay_interactive(sock, jid, {
                "header": {"title": footer or "Levatain-MD"},
                "body": {"text": caption},
                "footer": {"text": footer},
                "nativeFlowMessage": {"buttons": [
                    _button("single_select", {"title": "Select Category", "sections": sections}),
                    _button("quick_reply", {"display_text": "All Menu", "id": ".allmenu"}),
                ]},
            }, media)
        except Exception as exc:
            logger.warn(f"[menu] interactive list failed, text fallback: {exc}")
    lines = [caption, ""]
    for section in sections or []:
        for row in section.get("rows") or []:
            title = row.get("title") or ""
            description = row.get("description") or ""
            lines.append(f"• *{title}* — {description}")
    return await send_thumb_from_url(sock, jid, "\n".join(lines), quoted=quoted, thumb_url=thumb_url)


async def _relay_interactive(sock, jid, interactive: dict, media: Message | None = None):
    message = ParseDict(
        {"messageContextInfo": {"deviceListMetadata": {}, "deviceListMetadataVersion": 2},
         "interactiveMessage": interactive},
        Message(),
    )
    if media is not None:
        header = message.interactiveMessage.header
        header.hasMediaAttachment = True
        if media.videoMessage.ListFields():
            header.videoMessage.CopyFrom(media.videoMessage)
        else:
            header.imageMessage.CopyFrom(media.imageMessage)
    # neonize (Go) menambahkan node <biz> native_flow secara otomatis
    return await sock.client.send_message(to_jid(jid), message)


def _button(name: str, params: dict) -> dict:
    return {"name": name, "buttonParamsJSON": json.dumps(params)}


async def send_lang_picker(sock, jid, device: str, quoted=None):
    caption = (
        "🌐 *Choose your language / Pilih bahasa*\n\n"
        "This is used for AI replies.\nIni untuk bahasa balasan AI.\n\n"
        "_You can change it later with *.lang*_"
    )
    if supports_interactive(device):
        try:
            return await _relay_interactive(sock, jid, {
                "body": {"text": caption},
                "nativeFlowMessage": {"buttons": [
                    _button("quick_reply", {"display_text": "English 🇬🇧", "id": "lang_en"}),
                    _button("quick_reply", {"display_text": "Indonesia 🇮🇩", "id": "lang_id"}),
                ]},
            })
        except Exception as exc:
            logger.warn(f"[lang-picker] interactive failed: {exc}")
    text = caption + "\n\nReply with:\n• *EN* or *.lang en*\n• *ID* or *.lang id*"
    return await sock.send_message(jid, {"text": text}, quoted=quoted)

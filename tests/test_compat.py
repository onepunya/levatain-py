"""Uji lapisan Stareys tanpa jaringan: python tests/test_compat.py"""

import asyncio
import io
import sys
import tempfile
from pathlib import Path
from unittest.mock import create_autospec

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image
from stareys._engine import WhatsAppClient
from stareys._engine.messages.wa_message import WAMessage, WAMessageKey
from stareys._engine.socket.socket import WASocket

from src.wa.compat import Message, NewAClient, ParticipantChange, SendResult
from src.wa.sock import Sock, message_text


async def main():
    client = NewAClient(tempfile.mkdtemp())
    engine = create_autospec(WhatsAppClient, instance=True)
    engine.socket = create_autospec(WASocket, instance=True)
    engine._alt_jid_preserve_device.return_value = None
    engine._send_proto_message.return_value = "ID1"
    engine._prepare_media_upload.return_value = (None, None)
    client.stareys._engine = engine

    got = []

    async def on_message(_client, event):
        got.append(event)

    client.on("message", on_message)
    proto_msg = Message(conversation=".ping")
    item = WAMessage(key=WAMessageKey("628111@s.whatsapp.net", "3AAA", False),
                     message_timestamp=1, message=proto_msg, push_name="Tes")
    await client._deliver(item)
    event = got[0]
    assert message_text(event) == ".ping"
    assert str(event.Info.MessageSource.Chat) == "628111@s.whatsapp.net"

    settings = type("S", (), {"bot_name": "bot", "sticker_pack": "pack", "owner_number": "628999"})()
    sock = Sock(client=client, settings=settings)
    image = io.BytesIO()
    Image.new("RGB", (20, 20)).save(image, "PNG")

    def sent():
        return engine._send_proto_message.await_args

    await sock.send_message("628111", "halo")
    assert sent().args[1].conversation == "halo"
    await sock.send_message("628111", {"text": "balas"}, quoted=event)
    assert sent().args[1].extendedTextMessage.contextInfo.stanzaId == "3AAA"
    await sock.send_message("120@g.us", {"text": "@628111", "mentions": ["628111@s.whatsapp.net"]})
    assert list(sent().args[1].extendedTextMessage.contextInfo.mentionedJid) == ["628111@s.whatsapp.net"]
    for kind, field, data in (("image", "imageMessage", image.getvalue()),
                              ("audio", "audioMessage", b"OggS0000"),
                              ("video", "videoMessage", b"0000ftypisom"),
                              ("document", "documentMessage", b"isi"),
                              ("sticker", "stickerMessage", image.getvalue())):
        result = await sock.send_message("628111", {kind: data})
        assert isinstance(result, SendResult), kind
        assert sent().args[1].HasField(field), kind
        assert sent().kwargs["stanza_type"] == "media", kind
    await client.send_message("628111@s.whatsapp.net", Message(ptvMessage=Message.VideoMessage()))
    assert sent().kwargs["enc_extra_attrs"] == {"mediatype": "ptv"}
    await sock.send_message("628111", {"react": ("👍", "3AAA", event.Info.MessageSource.Sender)})
    assert sent().args[1].reactionMessage.key.id == "3AAA"
    assert client.update_group_participants and ParticipantChange.REMOVE.value == "remove"
    print("compat OK")


if __name__ == "__main__":
    asyncio.run(main())

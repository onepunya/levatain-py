import asyncio
import json
from datetime import datetime
from zoneinfo import ZoneInfo

from src.util.logger import logger

SECRET_EVENTS = ("creds.", "app_state.")
TRIGGERS = ("message", "notification", "call", "chatstate", "presence")


def now() -> str:
    return datetime.now(ZoneInfo("Asia/Jakarta")).strftime("%H:%M:%S.%f")[:-3]


def to_xml(node, depth: int = 0) -> str:
    pad = "  " * depth
    attrs = "".join(f' {k}="{v}"' for k, v in node.attrs.items())
    content = node.content
    if content is None:
        return f"{pad}<{node.tag}{attrs}/>"
    if isinstance(content, list):
        inner = "\n".join(to_xml(child, depth + 1) for child in content)
        return f"{pad}<{node.tag}{attrs}>\n{inner}\n{pad}</{node.tag}>"
    if isinstance(content, (bytes, bytearray)):
        text = bytes(content).decode("utf-8", "replace")
        content = text if text.isprintable() else "hex:" + bytes(content).hex()
    return f"{pad}<{node.tag}{attrs}>{content}</{node.tag}>"


class FullTrace:
    LIMIT = 3000

    def __init__(self) -> None:
        self.entries: list[tuple[str, str, str]] = []
        self.own_ids: set[str] = set()
        self.dropped = 0
        self.task: asyncio.Task | None = None

    @property
    def active(self) -> bool:
        return self.task is not None

    def add(self, kind: str, message_id: str, text: str) -> None:
        if not self.active:
            return
        if len(self.entries) >= self.LIMIT:
            self.dropped += 1
            return
        self.entries.append((kind, message_id, f"--- {now()} {text}"))

    async def incoming(self, node) -> None:
        self.add(node.tag, node.attrs.get("id", ""), "IN\n" + to_xml(node))

    async def outgoing(self, node) -> None:
        self.add(node.tag, node.attrs.get("id", ""), "OUT\n" + to_xml(node))

    async def event(self, event) -> None:
        if event.name.startswith(SECRET_EVENTS):
            body = "(kredensial akun, tidak direkam)"
        else:
            body = json.dumps(event.data, indent=1, ensure_ascii=False, default=str)
        self.add("event", "", f"EVENT {event.name}\n{body}")

    def take(self) -> str:
        useful = [e for e in self.entries
                  if e[1] not in self.own_ids and not any(i in e[2] for i in self.own_ids)]
        if not any(kind in TRIGGERS for kind, _, _ in useful):
            self.entries = useful[-200:]
            return ""
        self.entries = []
        note = f"\n\n{self.dropped} entri terlewat karena penuh" if self.dropped else ""
        self.dropped = 0
        return "\n\n".join(text for _, _, text in useful) + note

    def start(self, send) -> None:
        self.stop()
        self.task = asyncio.create_task(self._loop(send))

    def stop(self) -> None:
        if self.task:
            self.task.cancel()
        self.task = None
        self.entries, self.dropped = [], 0

    async def _loop(self, send) -> None:
        while True:
            await asyncio.sleep(15)
            report = self.take()
            if not report:
                continue
            name = f"stareys-trace-{datetime.now(ZoneInfo('Asia/Jakarta')):%H%M%S}.txt"
            try:
                result = await send(report.encode(), name)
                self.own_ids.add(result.ID)
            except Exception as exc:
                logger.warn(f"[trace] gagal kirim: {exc}")

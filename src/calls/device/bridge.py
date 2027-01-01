import asyncio
import json
from pathlib import Path

from src.calls.device.installer import binary_path
from src.util.logger import logger


class BridgeError(RuntimeError):
    pass


class CallBridge:
    def __init__(self):
        self.process = None
        self.handler = None
        self.tasks: set = set()
        self.ready = asyncio.Event()
        self.need_pair = False

    @property
    def running(self) -> bool:
        return self.process is not None and self.process.returncode is None

    def _spawn(self, coro):
        task = asyncio.create_task(coro)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def start(self, base_dir: Path, handler) -> None:
        self.handler = handler
        if self.running:
            return
        binary = binary_path(base_dir)
        if not binary.is_file():
            raise BridgeError("callbridge binary not found. Build it: sh src/calls/device/build.sh")
        (base_dir / "session").mkdir(parents=True, exist_ok=True)
        (base_dir / "logs").mkdir(parents=True, exist_ok=True)
        self.ready.clear()
        self.need_pair = False
        with open(base_dir / "logs/callbridge.log", "ab") as log:
            self.process = await asyncio.create_subprocess_exec(
                str(binary),
                str(base_dir / "session/callbridge.db"),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=log,
            )
        self._spawn(self._read(self.process))

    async def _read(self, process) -> None:
        while True:
            line = await process.stdout.readline()
            if not line:
                break
            try:
                event = json.loads(line)
                name = event["event"]
            except (ValueError, KeyError, TypeError):
                continue
            if name == "ready":
                self.need_pair = False
                self.ready.set()
            elif name in ("need_pair", "logged_out"):
                self.need_pair = True
                self.ready.clear()
            elif name == "error":
                logger.warn(f"[call] {event.get('message')}")
            if self.handler:
                self._spawn(self._safe(event))
        self.ready.clear()
        if self.handler:
            self._spawn(self._safe({"event": "exit"}))

    async def _safe(self, event: dict) -> None:
        try:
            await self.handler(event)
        except Exception as exc:
            logger.error(f"[call] {type(exc).__name__}: {exc}")

    async def send(self, **command) -> None:
        if not self.running:
            raise BridgeError("call bridge is not running")
        self.process.stdin.write((json.dumps(command) + "\n").encode())
        await self.process.stdin.drain()

    async def stop(self) -> None:
        process, self.process = self.process, None
        self.handler = None
        if process is None or process.returncode is not None:
            return
        process.stdin.close()
        try:
            await asyncio.wait_for(process.wait(), timeout=5)
        except asyncio.TimeoutError:
            process.kill()


bridge = CallBridge()

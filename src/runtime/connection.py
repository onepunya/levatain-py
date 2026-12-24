import asyncio
import signal
import time

import segno
from neonize.aioze.client import NewAClient
from neonize.aioze.events import (
    CallOfferEv,
    ConnectedEv,
    DisconnectedEv,
    GroupInfoEv,
    JoinedGroupEv,
    KeepAliveRestoredEv,
    KeepAliveTimeoutEv,
    LoggedOutEv,
    MessageEv,
    PairStatusEv,
    PushNameEv,
    StreamReplacedEv,
)

from src.config import config_ref
from src.core.loader import load_plugins, plugins
from src.runtime import events as runtime_events
from src.runtime import state as runtime_state
from src.runtime.listeners import on_message
from src.storage.db import flush_db, init_db
from src.util.logger import logger
from src.wa.jid import jid_to_string
from src.wa.sock import Sock

RECONNECT_BASE = 5.0
RECONNECT_MAX = 60.0


class Bot:
    def __init__(self, settings):
        self.settings = settings
        self.started_at = time.time()
        self.client = None
        self.sock = None
        self.booted = False
        self.stopping = False
        self.logged_out = False
        self.pair_requested = False
        self.attempt_connected = False

    async def setup(self) -> None:
        self.settings.media_dir.mkdir(parents=True, exist_ok=True)
        self.settings.session_path.parent.mkdir(parents=True, exist_ok=True)
        self.settings.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.settings.logs_dir.mkdir(parents=True, exist_ok=True)

    async def boot_once(self, sock) -> None:
        if self.booted:
            return
        await init_db()
        # load_plugins is synchronous and returns a counters dict — do not await it
        load_plugins(self.settings.plugins_dir)
        self.booted = True

    def _build_client(self) -> NewAClient:
        client = NewAClient(str(self.settings.session_path))
        client.qr(self._on_qr)
        client.event(MessageEv)(self._on_message)
        client.event(PushNameEv)(self._on_push_name)
        client.event(GroupInfoEv)(self._on_group_info)
        client.event(CallOfferEv)(self._on_call)
        client.event(JoinedGroupEv)(self._on_joined_group)
        client.event(ConnectedEv)(self._on_connected)
        client.event(DisconnectedEv)(self._on_disconnected)
        client.event(PairStatusEv)(self._on_pair_status)
        client.event(LoggedOutEv)(self._on_logged_out)
        client.event(StreamReplacedEv)(self._on_stream_replaced)
        client.event(KeepAliveTimeoutEv)(self._on_keepalive_timeout)
        client.event(KeepAliveRestoredEv)(self._on_keepalive_restored)
        return client

    async def _on_qr(self, client, qr_data) -> None:
        if self.settings.pairing_mode == "code":
            if not self.pair_requested:
                self.pair_requested = True
                await self._request_pair_code(client)
            return
        data = qr_data.decode("utf-8", errors="replace") if isinstance(qr_data, (bytes, bytearray)) else str(qr_data)
        try:
            await asyncio.to_thread(self._write_qr, data)
        except Exception as exc:
            logger.error(f"Failed to write QR: {exc}")

    def _write_qr(self, data: str) -> None:
        qr = segno.make_qr(data)
        path = self.settings.qr_path
        path.parent.mkdir(parents=True, exist_ok=True)
        qr.save(str(path), scale=10, border=4)
        qr.terminal(compact=True)
        logger.info(f"QR saved to {path}. Scan it from WhatsApp > Linked devices.")

    async def _request_pair_code(self, client) -> None:
        phone = self.settings.pairing_number
        if not phone:
            logger.error("PAIRING_NUMBER / PAIRING_PHONE is not set. A pairing code cannot be requested.")
            return
        logger.info(f"Requesting pairing code for {'•' * max(0, len(phone) - 4)}{phone[-4:]}")
        try:
            code = await client.PairPhone(phone, self.settings.pairing_push)
        except Exception as exc:
            logger.error(f"Pairing failed: {type(exc).__name__}: {exc}")
            self.pair_requested = False
            return
        formatted = self._format_pair_code(str(code))
        logger.pairing(formatted, self.settings.pairing_code_label)
        logger.info("WhatsApp → Linked devices → Link with phone number → enter the code above")

    def _format_pair_code(self, code: str) -> str:
        clean = "".join(code.split())
        size = self.settings.pairing_code_group_size
        groups = [clean[i:i + size] for i in range(0, len(clean), size)] or [clean]
        return self.settings.pairing_code_separator.join(groups)

    async def _on_message(self, client, event) -> None:
        sock = self.sock
        if sock is None:
            return
        await on_message(sock, event)

    async def _on_push_name(self, client, event) -> None:
        if self.sock is None:
            return
        try:
            await runtime_events.handle_push_name(self.sock, event)
        except Exception as exc:
            logger.error(f"Push name handler failed: {type(exc).__name__}: {exc}")

    async def _on_group_info(self, client, event) -> None:
        if self.sock is None:
            return
        try:
            await runtime_events.handle_group_info(self.sock, event)
        except Exception as exc:
            logger.error(f"Group info handler failed: {type(exc).__name__}: {exc}")

    async def _on_call(self, client, event) -> None:
        if self.sock is None:
            return
        try:
            await runtime_events.handle_call(self.sock, event)
        except Exception as exc:
            logger.error(f"Call handler failed: {type(exc).__name__}: {exc}")

    async def _on_joined_group(self, client, event) -> None:
        if self.sock is None:
            return
        try:
            await runtime_events.handle_joined_group(self.sock, event)
        except Exception as exc:
            logger.error(f"Joined group handler failed: {type(exc).__name__}: {exc}")

    async def _on_connected(self, client, event) -> None:
        self.attempt_connected = True
        runtime_state.set_connected(True)
        sock = self.sock
        me = getattr(client, "me", None)
        info = jid_to_string(me.JID) if me is not None else "unknown"
        logger.success("✅ Bot connected!")
        try:
            await self.boot_once(sock)
        except Exception as exc:
            logger.error(f"Boot failed: {type(exc).__name__}: {exc}")
        try:
            from src.runtime.scheduler import start_scheduler

            start_scheduler(sock)
        except Exception as exc:
            logger.error(f"Scheduler failed: {type(exc).__name__}: {exc}")
        try:
            from src.runtime.background import start_background_jobs
            from src.runtime.reminders import start_reminders

            start_reminders()
            start_background_jobs()
        except Exception as exc:
            logger.error(f"Background jobs failed: {type(exc).__name__}: {exc}")
        logger.info(f"Connected as {info} | {len(plugins)} commands | Owner: {self.settings.owner_number or '(not set)'}")

    async def _on_disconnected(self, client, event) -> None:
        self.attempt_connected = False
        runtime_state.set_connected(False)
        logger.warning(f"Disconnected (status={getattr(event, 'status', '?')})")

    async def _on_pair_status(self, client, event) -> None:
        if event.Status == PairStatusEv.ERROR:
            logger.error(f"Pairing failed: {event.Error}")
            return
        logger.info(f"Paired as {jid_to_string(event.ID)}")

    async def _on_logged_out(self, client, event) -> None:
        self.logged_out = True
        self.stopping = True
        logger.error("Session logged out! Delete the session/ folder and restart.")

    async def _on_stream_replaced(self, client, event) -> None:
        logger.error("Session replaced by another device. Stop the other instance.")

    async def _on_keepalive_timeout(self, client, event) -> None:
        logger.warning("Keepalive timeout")

    async def _on_keepalive_restored(self, client, event) -> None:
        logger.info("Keepalive restored")

    def _install_signals(self) -> None:
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, lambda: asyncio.create_task(self.shutdown()))
            except NotImplementedError:
                pass

    async def run(self) -> None:
        await self.setup()
        self._install_signals()
        try:
            from src.dashboard.dashboard import start_dashboard

            start_dashboard()
        except Exception as exc:
            logger.error(f"Dashboard failed: {type(exc).__name__}: {exc}")
        backoff = RECONNECT_BASE
        try:
            while not self.stopping:
                self.pair_requested = False
                self.attempt_connected = False
                client = self._build_client()
                self.client = client
                sock = Sock(client=client, settings=self.settings)
                sock.bot = self
                self.sock = sock
                runtime_state.set_runtime(self, sock)
                logger.info("Starting client")
                try:
                    await client.connect()
                    await client.idle()
                except asyncio.CancelledError:
                    if self.stopping:
                        break
                    raise
                except Exception as exc:
                    logger.error(f"Connection loop stopped: {type(exc).__name__}: {exc}")
                if self.stopping or self.logged_out:
                    break
                try:
                    await client.stop()
                except Exception:
                    pass
                if self.attempt_connected:
                    backoff = RECONNECT_BASE
                logger.warning(f"Connection closed. Reconnecting in {backoff:.0f}s")
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, RECONNECT_MAX)
        finally:
            await flush_db()

    async def shutdown(self) -> None:
        if self.stopping:
            return
        self.stopping = True
        logger.info("Stopping bot")
        runtime_state.set_connected(False)
        try:
            from src.dashboard.dashboard import stop_dashboard
            from src.dashboard.tunnel import stop_tunnel

            stop_tunnel()
            stop_dashboard()
        except Exception:
            pass
        client = self.client
        if client is None:
            return
        try:
            await client.stop()
        except Exception:
            pass

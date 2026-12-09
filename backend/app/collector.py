"""Coletor BLE: scanner Bleak -> fila -> consumidor serial.

O callback de detecção só filtra e enfileira (nada de I/O); quem decodifica,
consolida sessões e aplica timeouts é a task consumidora. Falha do scanner
vira estado `retrying` com backoff limitado — nunca derruba a API.
Cada sessão concluída é entregue ao sink `on_session` (a persistência) e
mantida em `completed_sessions` para inspeção/testes.
"""

import asyncio
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from .ble import (
    SCALE_SERVICE_UUID,
    CompletedSession,
    SessionConsolidator,
    decode_packet,
)


@dataclass(frozen=True)
class CollectorSnapshot:
    state: str  # not_configured | stopped | scanning | retrying
    last_capture_at: datetime | None = None
    error: str | None = None


@dataclass(frozen=True)
class _BleEvent:
    raw: bytes
    rssi_dbm: int | None
    received_at: datetime
    mono: float


def _default_scanner_factory(callback):
    from bleak import BleakScanner

    return BleakScanner(detection_callback=callback)


class Collector:
    def __init__(
        self,
        *,
        address: str | None,
        timeout_s: float = 60.0,
        dedup_window_s: float = 10.0,
        enabled: bool = True,
        scanner_factory=None,
        retry_base_s: float = 1.0,
        on_session: Callable[[CompletedSession], None] | None = None,
    ):
        self._address = address.upper() if address else None
        self._enabled = bool(enabled and self._address)
        self._scanner_factory = scanner_factory or _default_scanner_factory
        self._on_session = on_session
        self._retry_base_s = float(retry_base_s)
        self._consolidator = SessionConsolidator(timeout_s, dedup_window_s)
        self._queue: asyncio.Queue[_BleEvent] | None = None
        self._tasks: list[asyncio.Task] = []
        self._stopping = False
        self._state = "stopped" if self._address else "not_configured"
        self._error: str | None = None
        self._last_capture_at: datetime | None = None
        self.completed_sessions: list[CompletedSession] = []

    def snapshot(self) -> CollectorSnapshot:
        return CollectorSnapshot(
            state=self._state,
            last_capture_at=self._last_capture_at,
            error=self._error,
        )

    async def start(self) -> None:
        if not self._enabled:
            return
        self._stopping = False
        self._queue = asyncio.Queue(maxsize=1024)
        self._tasks = [
            asyncio.create_task(self._consumer()),
            asyncio.create_task(self._scan_loop()),
        ]

    async def stop(self) -> None:
        self._stopping = True
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks = []
        self._state = "stopped" if self._address else "not_configured"

    def _on_detection(self, device, advertisement) -> None:
        # Sem I/O neste callback: só filtra pelo dispositivo configurado e
        # pelo UUID do serviço, e enfileira o pacote bruto.
        if self._queue is None or not self._address:
            return
        if (getattr(device, "address", "") or "").upper() != self._address:
            return
        service_data = getattr(advertisement, "service_data", None) or {}
        raw = None
        for uuid, data in service_data.items():
            if str(uuid).lower() == SCALE_SERVICE_UUID:
                raw = data
                break
        if raw is None:
            return
        event = _BleEvent(
            raw=bytes(raw),
            rssi_dbm=getattr(advertisement, "rssi", None),
            received_at=datetime.now(timezone.utc),
            mono=time.monotonic(),
        )
        try:
            self._queue.put_nowait(event)
        except asyncio.QueueFull:
            pass  # consumidor atrasado: descarta o anúncio, nunca bloqueia

    def _handle(self, completed: CompletedSession | None) -> None:
        if completed is not None:
            self.completed_sessions.append(completed)
            self._last_capture_at = completed.measured_at
            if self._on_session is not None:
                try:
                    self._on_session(completed)
                except Exception as exc:  # persistência falhou: consumidor segue vivo
                    self._error = f"persistência: {exc}"[:200]

    async def _consumer(self) -> None:
        assert self._queue is not None
        while True:
            try:
                event = await asyncio.wait_for(self._queue.get(), timeout=1.0)
            except TimeoutError:
                self._handle(self._consolidator.check_timeouts(time.monotonic()))
                continue
            try:
                pkt = decode_packet(event.raw)
                if pkt is not None:
                    self._handle(
                        self._consolidator.feed(
                            pkt,
                            raw_hex=event.raw.hex(),
                            rssi_dbm=event.rssi_dbm,
                            received_at=event.received_at,
                            mono=event.mono,
                        )
                    )
            finally:
                self._queue.task_done()

    async def _scan_loop(self) -> None:
        attempt = 0
        while not self._stopping:
            try:
                scanner = self._scanner_factory(self._on_detection)
                async with scanner:
                    self._state = "scanning"
                    self._error = None
                    attempt = 0
                    while not self._stopping:
                        await asyncio.sleep(0.5)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # scanner falhou: API continua no ar
                if self._stopping:
                    break
                self._state = "retrying"
                self._error = (str(exc) or exc.__class__.__name__)[:200]
                attempt += 1
                delay = min(self._retry_base_s * 2 ** (attempt - 1), 30.0)
                await asyncio.sleep(delay)

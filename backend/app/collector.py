"""Coletor BLE multi-balança: scanner Bleak -> fila -> consumidor serial.

O callback de detecção só filtra/roteia e enfileira (nada de I/O); quem
decodifica, consolida sessões e aplica timeouts é a task consumidora, com
um consolidador por balança cadastrada. Falha do scanner vira estado
`retrying` com backoff limitado — nunca derruba a API. Cada sessão
concluída é entregue ao sink `on_session` (persistência) junto com a rota
(dono/protocolo) da balança que a originou.

`set_devices()` atualiza as rotas em execução (sem reiniciar o processo) e
`start_discovery()` abre uma janela para encontrar balanças ainda não
cadastradas durante o onboarding em Ajustes.
"""

import asyncio
import time
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Callable, Iterable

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
class DeviceRoute:
    address: str
    profile_id: int
    device_id: int
    protocol: str = "xiaomi_mibfs_v1"
    service_uuid: str = SCALE_SERVICE_UUID


@dataclass(frozen=True)
class _BleEvent:
    raw: bytes
    route: DeviceRoute
    rssi_dbm: int | None
    received_at: datetime
    mono: float


@dataclass
class _Candidate:
    address: str
    name: str | None
    rssi_dbm: int | None
    last_seen_at: datetime
    stable_seen: bool = False


def _default_scanner_factory(callback):
    from bleak import BleakScanner

    return BleakScanner(detection_callback=callback)


class Collector:
    def __init__(
        self,
        *,
        routes: Iterable[DeviceRoute] = (),
        timeout_s: float = 60.0,
        dedup_window_s: float = 10.0,
        enabled: bool = True,
        scanner_factory=None,
        retry_base_s: float = 1.0,
        on_session: Callable[[CompletedSession, DeviceRoute], None] | None = None,
    ):
        self._enabled = bool(enabled)
        self._scanner_factory = scanner_factory or _default_scanner_factory
        self._on_session = on_session
        self._retry_base_s = float(retry_base_s)
        self._timeout_s = float(timeout_s)
        self._dedup_window_s = float(dedup_window_s)
        self._routes: dict[str, DeviceRoute] = {}
        self._consolidators: dict[str, SessionConsolidator] = {}
        self._queue: asyncio.Queue[_BleEvent] | None = None
        self._tasks: list[asyncio.Task] = []
        self._stopping = False
        self._discovery_until: float | None = None
        self._candidates: dict[str, _Candidate] = {}
        self._error: str | None = None
        self._last_capture_at: datetime | None = None
        self.completed_sessions: list[CompletedSession] = []
        self.set_devices(routes)
        self._state = "stopped" if self._routes else "not_configured"

    # -- estado e configuração em execução -----------------------------------
    def snapshot(self) -> CollectorSnapshot:
        return CollectorSnapshot(
            state=self._state,
            last_capture_at=self._last_capture_at,
            error=self._error,
        )

    @property
    def is_enabled(self) -> bool:
        return self._enabled

    def _idle_state(self) -> str:
        return "stopped" if (self._routes or not self._enabled) else "not_configured"

    def set_devices(self, routes: Iterable[DeviceRoute]) -> None:
        normalized: dict[str, DeviceRoute] = {}
        for route in routes:
            clean = replace(
                route,
                address=route.address.strip().upper(),
                service_uuid=(route.service_uuid or SCALE_SERVICE_UUID).lower(),
            )
            normalized[clean.address] = clean
        self._routes = normalized
        # Balanças removidas/desabilitadas perdem a sessão em aberto.
        self._consolidators = {
            addr: c for addr, c in self._consolidators.items() if addr in normalized
        }
        for addr in list(self._candidates):
            if addr in normalized:
                del self._candidates[addr]
        if self._tasks and not self._scanner_wanted():
            self._state = self._idle_state()

    def _discovery_active(self) -> bool:
        return self._discovery_until is not None and time.monotonic() < self._discovery_until

    def _scanner_wanted(self) -> bool:
        return bool(self._routes) or self._discovery_active()

    async def start_discovery(self, window_s: float = 60.0) -> None:
        self._candidates = {}
        self._discovery_until = time.monotonic() + float(window_s)
        if not self._tasks and self._enabled:
            await self.start()

    def discovery_snapshot(self) -> dict:
        active = self._discovery_active()
        expires_at = (
            datetime.fromtimestamp(self._discovery_until, tz=timezone.utc)
            if self._discovery_until is not None
            else None
        )
        candidates = [
            {
                "address": c.address,
                "name": c.name,
                "rssi_dbm": c.rssi_dbm,
                "last_seen_at": c.last_seen_at.isoformat().replace("+00:00", "Z"),
                "stable_seen": c.stable_seen,
            }
            for c in sorted(
                self._candidates.values(),
                key=lambda c: c.last_seen_at,
                reverse=True,
            )
        ]
        return {
            "active": active,
            "expires_at": expires_at.isoformat().replace("+00:00", "Z") if expires_at else None,
            "candidates": candidates,
        }

    # -- ciclo de vida ---------------------------------------------------------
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
        self._state = self._idle_state() if not self._enabled else "stopped"
        if not self._routes and not self._enabled:
            self._state = "not_configured"

    # -- detecção (callback Bleak: sem I/O) ------------------------------------
    def _on_detection(self, device, advertisement) -> None:
        address = (getattr(device, "address", "") or "").upper()
        if not address:
            return
        service_data = getattr(advertisement, "service_data", None) or {}
        by_uuid = {str(k).lower(): v for k, v in service_data.items()}
        route = self._routes.get(address)
        if route is not None:
            raw = by_uuid.get(route.service_uuid.lower())
            if raw is None or self._queue is None:
                return
            event = _BleEvent(
                raw=bytes(raw),
                route=route,
                rssi_dbm=getattr(advertisement, "rssi", None),
                received_at=datetime.now(timezone.utc),
                mono=time.monotonic(),
            )
            try:
                self._queue.put_nowait(event)
            except asyncio.QueueFull:
                pass  # consumidor atrasado: descarta o anúncio, nunca bloqueia
            return
        if self._discovery_active():
            raw = by_uuid.get(SCALE_SERVICE_UUID)
            if raw is None:
                return
            now = datetime.now(timezone.utc)
            pkt = decode_packet(bytes(raw))
            candidate = self._candidates.get(address)
            if candidate is None:
                candidate = _Candidate(
                    address=address,
                    name=getattr(advertisement, "local_name", None)
                    or getattr(device, "name", None),
                    rssi_dbm=getattr(advertisement, "rssi", None),
                    last_seen_at=now,
                )
                self._candidates[address] = candidate
            candidate.last_seen_at = now
            candidate.rssi_dbm = getattr(advertisement, "rssi", None)
            candidate.name = (
                getattr(advertisement, "local_name", None)
                or getattr(device, "name", None)
                or candidate.name
            )
            if pkt is not None and pkt.stable:
                candidate.stable_seen = True

    def _consolidator_for(self, route: DeviceRoute) -> SessionConsolidator:
        consolidator = self._consolidators.get(route.address)
        if consolidator is None:
            consolidator = SessionConsolidator(self._timeout_s, self._dedup_window_s)
            self._consolidators[route.address] = consolidator
        return consolidator

    def _handle(
        self, completed: CompletedSession | None, route: DeviceRoute
    ) -> None:
        if completed is not None:
            self.completed_sessions.append(completed)
            self._last_capture_at = completed.measured_at
            if self._on_session is not None:
                try:
                    self._on_session(completed, route)
                except Exception as exc:  # persistência falhou: consumidor segue vivo
                    self._error = f"persistência: {exc}"[:200]

    async def _consumer(self) -> None:
        assert self._queue is not None
        while True:
            try:
                event = await asyncio.wait_for(self._queue.get(), timeout=1.0)
            except TimeoutError:
                now = time.monotonic()
                for address, consolidator in list(self._consolidators.items()):
                    route = self._routes.get(address)
                    if route is not None:
                        self._handle(consolidator.check_timeouts(now), route)
                continue
            try:
                pkt = decode_packet(event.raw)
                if pkt is not None:
                    self._handle(
                        self._consolidator_for(event.route).feed(
                            pkt,
                            raw_hex=event.raw.hex(),
                            rssi_dbm=event.rssi_dbm,
                            received_at=event.received_at,
                            mono=event.mono,
                        ),
                        event.route,
                    )
            finally:
                self._queue.task_done()

    async def _scan_loop(self) -> None:
        attempt = 0
        while not self._stopping:
            if not self._scanner_wanted():
                self._state = self._idle_state()
                await asyncio.sleep(0.5)
                continue
            try:
                scanner = self._scanner_factory(self._on_detection)
                async with scanner:
                    self._state = "scanning"
                    self._error = None
                    attempt = 0
                    while not self._stopping and self._scanner_wanted():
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

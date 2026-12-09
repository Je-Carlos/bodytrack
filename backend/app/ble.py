"""Parser do protocolo BLE da Xiaomi Mi Body Composition Scale 2 (XMTZC05HM).

Layout (service data 181B, 13 bytes, little-endian) em docs/BLE_PROTOCOL.md.
Funções puras, sem I/O: a coleta (Bleak) e a persistência ficam em outros
módulos. O relógio da balança é ignorado; quem data a medição é o coletor.
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4

SCALE_SERVICE_UUID = "0000181b-0000-1000-8000-00805f9b34fb"

_FLAG_IMPEDANCE = 0x02
_FLAG_STABLE = 0x20
_FLAG_REMOVED = 0x80

_UNIT_KG = 0x02
_UNIT_LB = 0x03


@dataclass(frozen=True)
class ParsedPacket:
    weight_kg: float | None
    stable: bool
    removed: bool
    impedance_ohm: int | None


def decode_packet(data: bytes) -> ParsedPacket | None:
    """Decodifica um anúncio. Tamanho diferente de 13 bytes -> None.

    Unidade desconhecida (ex.: 0x06) não produz peso, mas as flags são
    preservadas — `removed` precisa encerrar o ciclo mesmo nesse formato.
    Sem arredondamento aqui: arredondar é só na exibição.
    """
    if len(data) != 13:
        return None
    unit, flags = data[0], data[1]
    raw_weight = int.from_bytes(data[11:13], "little")
    if unit == _UNIT_KG:
        weight_kg: float | None = raw_weight / 200
    elif unit == _UNIT_LB:
        weight_kg = raw_weight / 100 * 0.45359237
    else:
        weight_kg = None
    raw_impedance = int.from_bytes(data[9:11], "little")
    impedance_ohm = (
        raw_impedance
        if flags & _FLAG_IMPEDANCE and 0 < raw_impedance < 3000
        else None
    )
    return ParsedPacket(
        weight_kg=weight_kg,
        stable=bool(flags & _FLAG_STABLE),
        removed=bool(flags & _FLAG_REMOVED),
        impedance_ohm=impedance_ohm,
    )


@dataclass(frozen=True)
class CompletedSession:
    session_id: str
    measured_at: datetime
    weight_kg: float
    impedance_ohm: int | None
    raw_payload_hex: str
    rssi_dbm: int | None
    ended_reason: str  # "removed" | "timeout"


@dataclass
class _Candidate:
    session_id: str
    measured_at: datetime
    weight_kg: float
    impedance_ohm: int | None
    raw_payload_hex: str
    rssi_dbm: int | None
    last_seen_mono: float


class SessionConsolidator:
    """Máquina de estados de uma pesagem. Pura e síncrona (sem I/O).

    Regras (docs/BLE_PROTOCOL.md e ARCHITECTURE ADR-02): instável nunca vira
    registro nem descarta o candidato; estável abre/atualiza a sessão e a BIA
    tardia entra na mesma; fecha em `removed` ou no timeout de inatividade.
    Retransmissão isolada do pacote que fechou a sessão anterior, dentro da
    janela de dedup e sem instável intermediário, é ignorada. Peso nunca é
    chave de identidade: sessões distintas com o mesmo peso são aceitas.
    """

    def __init__(self, timeout_s: float = 60.0, dedup_window_s: float = 10.0):
        self.timeout_s = float(timeout_s)
        self.dedup_window_s = float(dedup_window_s)
        self._candidate: _Candidate | None = None
        self._cycle_active = False
        self._last_closed_fingerprint: str | None = None
        self._last_closed_mono: float | None = None

    def feed(
        self,
        pkt: ParsedPacket,
        *,
        raw_hex: str,
        rssi_dbm: int | None,
        received_at: datetime,
        mono: float,
    ) -> CompletedSession | None:
        if pkt.removed:
            completed = self._close("removed", mono) if self._candidate else None
            self._cycle_active = False
            return completed
        if not pkt.stable:
            self._cycle_active = True
            if self._candidate is not None:
                self._candidate.last_seen_mono = mono
            return None
        if pkt.weight_kg is None:
            return None
        if self._candidate is None:
            if self._is_retransmission(raw_hex, mono):
                return None
            self._candidate = _Candidate(
                session_id=str(uuid4()),
                measured_at=received_at,
                weight_kg=pkt.weight_kg,
                impedance_ohm=pkt.impedance_ohm,
                raw_payload_hex=raw_hex,
                rssi_dbm=rssi_dbm,
                last_seen_mono=mono,
            )
        else:
            self._candidate.weight_kg = pkt.weight_kg
            if pkt.impedance_ohm is not None:
                self._candidate.impedance_ohm = pkt.impedance_ohm
            self._candidate.raw_payload_hex = raw_hex
            self._candidate.rssi_dbm = rssi_dbm
            self._candidate.last_seen_mono = mono
        return None

    def check_timeouts(self, mono: float) -> CompletedSession | None:
        if (
            self._candidate is not None
            and mono - self._candidate.last_seen_mono >= self.timeout_s
        ):
            return self._close("timeout", mono)
        return None

    def _is_retransmission(self, raw_hex: str, mono: float) -> bool:
        if self._cycle_active or self._last_closed_mono is None:
            return False
        if raw_hex != self._last_closed_fingerprint:
            return False
        return mono - self._last_closed_mono <= self.dedup_window_s

    def _close(self, reason: str, mono: float) -> CompletedSession:
        assert self._candidate is not None
        c = self._candidate
        self._candidate = None
        self._cycle_active = False
        self._last_closed_fingerprint = c.raw_payload_hex
        self._last_closed_mono = mono
        return CompletedSession(
            session_id=c.session_id,
            measured_at=c.measured_at,
            weight_kg=c.weight_kg,
            impedance_ohm=c.impedance_ohm,
            raw_payload_hex=c.raw_payload_hex,
            rssi_dbm=c.rssi_dbm,
            ended_reason=reason,
        )

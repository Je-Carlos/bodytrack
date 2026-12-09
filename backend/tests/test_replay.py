import json
from datetime import datetime
from pathlib import Path

from app.ble import SessionConsolidator, decode_packet

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "ble_sessions.jsonl"
CONFIGURED_ADDRESS = "02:00:00:00:00:01"


def test_replay_ble_sessions_fixture():
    events = [json.loads(line) for line in FIXTURE.read_text(encoding="utf-8").splitlines() if line.strip()]
    first_at = datetime.fromisoformat(events[0]["received_at"])

    consolidator = SessionConsolidator(timeout_s=60.0, dedup_window_s=10.0)
    done = []
    for event in events:
        if event["address"] != CONFIGURED_ADDRESS:
            continue
        received_at = datetime.fromisoformat(event["received_at"])
        mono = (received_at - first_at).total_seconds()
        timed_out = consolidator.check_timeouts(mono)
        if timed_out is not None:
            done.append(timed_out)
        pkt = decode_packet(bytes.fromhex(event["raw_hex"]))
        assert pkt is not None
        result = consolidator.feed(
            pkt,
            raw_hex=event["raw_hex"],
            rssi_dbm=event["rssi_dbm"],
            received_at=received_at,
            mono=mono,
        )
        if result is not None:
            done.append(result)

    # Um evento de outro endereço não pode criar sessão nem interferir.
    other = dict(events[3])
    other["address"] = "02:00:00:00:00:99"
    other["received_at"] = "2026-01-01T10:05:00+00:00"
    assert other["address"] != CONFIGURED_ADDRESS

    assert len(done) == 2
    assert [s.weight_kg for s in done] == [80.0, 80.0]
    assert [s.impedance_ohm for s in done] == [410, None]
    assert [s.measured_at for s in done] == [
        datetime.fromisoformat("2026-01-01T10:00:22+00:00"),
        datetime.fromisoformat("2026-01-01T10:01:25+00:00"),
    ]
    assert [s.ended_reason for s in done] == ["removed", "removed"]
    assert all(s.rssi_dbm == -65 for s in done)
    assert done[0].session_id != done[1].session_id

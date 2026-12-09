from datetime import datetime, timedelta, timezone

from app.ble import SessionConsolidator, decode_packet

BASE = datetime(2026, 1, 1, 10, 0, 0, tzinfo=timezone.utc)


def make_packet(flags, weight=16000, impedance=0, unit=2):
    return (
        bytes([unit, flags])
        + bytes(7)
        + impedance.to_bytes(2, "little")
        + weight.to_bytes(2, "little")
    )


def feed(c, mono, flags, **kw):
    raw = make_packet(flags, **kw)
    return c.feed(
        decode_packet(raw),
        raw_hex=raw.hex(),
        rssi_dbm=-65,
        received_at=BASE + timedelta(seconds=mono),
        mono=float(mono),
    )


def collect(c, steps):
    """Alimenta [(mono, flags, kwargs)] e retorna as sessões concluídas."""
    done = []
    for mono, flags, kw in steps:
        result = feed(c, mono, flags, **kw)
        if result is not None:
            done.append(result)
    return done


def test_stable_then_late_bia_same_session():
    c = SessionConsolidator()
    steps = [
        (0, 0x04, {"weight": 13000}),                      # instável: atividade
        (10, 0x24, {}),                                    # estável 80 kg, sem BIA
        (20, 0x04, {}),                                    # instável depois: não descarta
        (32, 0x26, {"impedance": 410}),                    # BIA tardia, mesma sessão
        (38, 0xA4, {"weight": 0, "unit": 6}),              # removido (unidade desconhecida)
    ]
    done = collect(c, steps)
    assert len(done) == 1
    s = done[0]
    assert s.weight_kg == 80.0
    assert s.impedance_ohm == 410
    assert s.measured_at == BASE + timedelta(seconds=10)
    assert s.ended_reason == "removed"
    assert s.session_id
    # Pacote relevante guardado é o da BIA.
    assert s.raw_payload_hex == make_packet(0x26, impedance=410).hex()


def test_weight_only_session():
    c = SessionConsolidator()
    done = collect(c, [(0, 0x24, {}), (10, 0xA4, {"weight": 0, "unit": 6})])
    assert len(done) == 1
    assert done[0].impedance_ohm is None
    assert done[0].raw_payload_hex == make_packet(0x24).hex()


def test_timeout_closes_without_removal():
    c = SessionConsolidator(timeout_s=60.0)
    assert feed(c, 0, 0x24) is None
    assert c.check_timeouts(59.0) is None
    done = c.check_timeouts(60.0)
    assert done is not None
    assert done.ended_reason == "timeout"
    assert done.weight_kg == 80.0


def test_activity_refreshes_timeout():
    c = SessionConsolidator(timeout_s=60.0)
    feed(c, 0, 0x24)
    feed(c, 50, 0x04)  # atividade renova a sessão
    assert c.check_timeouts(109.0) is None
    assert c.check_timeouts(110.0) is not None


def test_unstable_only_creates_nothing():
    c = SessionConsolidator()
    done = collect(c, [(0, 0x04, {"weight": 9000}), (5, 0xA4, {"weight": 0, "unit": 6})])
    assert done == []
    assert c.check_timeouts(500.0) is None


def test_two_sessions_same_weight_and_no_inherited_impedance():
    c = SessionConsolidator()
    done = collect(
        c,
        [
            (0, 0x24, {}),
            (12, 0x26, {"impedance": 410}),
            (18, 0xA4, {"weight": 0, "unit": 6}),   # fecha sessão 1 (com BIA)
            (30, 0x04, {}),                          # novo passo na balança
            (35, 0x24, {}),                          # estável, mesma sessão nova
            (45, 0xA4, {"weight": 0, "unit": 6}),   # fecha sessão 2 (sem BIA)
        ],
    )
    assert len(done) == 2
    assert done[0].weight_kg == done[1].weight_kg == 80.0
    assert done[0].session_id != done[1].session_id
    assert done[0].impedance_ohm == 410
    assert done[1].impedance_ohm is None


def test_isolated_retransmission_ignored():
    c = SessionConsolidator(dedup_window_s=10.0)
    done = collect(
        c,
        [
            (0, 0x24, {}),
            (12, 0x26, {"impedance": 410}),
            (18, 0xA4, {"weight": 0, "unit": 6}),   # fecha em mono=18
            (19, 0x26, {"impedance": 410}),          # retransmissão isolada (cópia exata)
            (30, 0xA4, {"weight": 0, "unit": 6}),
        ],
    )
    assert len(done) == 1
    assert c.check_timeouts(500.0) is None


def test_unstable_between_close_and_stable_is_new_session():
    c = SessionConsolidator(dedup_window_s=10.0)
    done = collect(
        c,
        [
            (0, 0x24, {}),
            (12, 0x26, {"impedance": 410}),
            (18, 0xA4, {"weight": 0, "unit": 6}),
            (19, 0x04, {}),                          # novo passo: evidência de novo ciclo
            (21, 0x26, {"impedance": 410}),          # mesmo pacote, mas é sessão nova
            (25, 0xA4, {"weight": 0, "unit": 6}),
        ],
    )
    assert len(done) == 2


def test_same_packet_after_dedup_window_is_new_session():
    c = SessionConsolidator(dedup_window_s=10.0)
    done = collect(
        c,
        [
            (0, 0x24, {}),
            (12, 0x26, {"impedance": 410}),
            (18, 0xA4, {"weight": 0, "unit": 6}),   # fecha em mono=18
            (40, 0x26, {"impedance": 410}),          # >10s depois: janela expirou
            (45, 0xA4, {"weight": 0, "unit": 6}),
        ],
    )
    assert len(done) == 2


def test_first_stable_without_unstable_is_accepted():
    # Pacotes instáveis podem se perder; estável isolado inicial não é retransmissão.
    c = SessionConsolidator()
    done = collect(c, [(0, 0x24, {}), (5, 0xA4, {"weight": 0, "unit": 6})])
    assert len(done) == 1


def test_unknown_unit_stable_creates_nothing():
    c = SessionConsolidator()
    done = collect(
        c,
        [
            (0, 0x20, {"unit": 6}),
            (5, 0xA4, {"weight": 0, "unit": 6}),
        ],
    )
    assert done == []

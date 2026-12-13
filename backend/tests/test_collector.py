import asyncio

from app.ble import SCALE_SERVICE_UUID
from app.collector import Collector, DeviceRoute
from app.store import Store

ADDR = "02:00:00:00:00:01"
ADDR2 = "02:00:00:00:00:02"
OTHER_ADDR = "02:00:00:00:00:99"


def route(address, profile_id=1, device_id=7):
    return DeviceRoute(address=address, profile_id=profile_id, device_id=device_id)


def packet(flags, weight=16000, impedance=0, unit=2):
    return (
        bytes([unit, flags])
        + bytes(7)
        + impedance.to_bytes(2, "little")
        + weight.to_bytes(2, "little")
    )


class FakeDevice:
    def __init__(self, address):
        self.address = address


class FakeAdvertisement:
    def __init__(self, data, uuid=SCALE_SERVICE_UUID, rssi=-65):
        self.service_data = {uuid: data} if data is not None else {}
        self.rssi = rssi


class FakeScanner:
    """Emite os anúncios falsos ao entrar no contexto, como o Bleak faria."""

    def __init__(self, callback, events):
        self.callback = callback
        self.events = events

    async def __aenter__(self):
        for device, advertisement in self.events:
            self.callback(device, advertisement)
        return self

    async def __aexit__(self, *exc):
        return False


class FailingScanner:
    def __init__(self, callback):
        self.callback = callback

    async def __aenter__(self):
        raise RuntimeError("bluetooth off")

    async def __aexit__(self, *exc):
        return False


def adv(address, flags, **kw):
    return FakeDevice(address), FakeAdvertisement(packet(flags, **kw))


def test_collector_completes_session_and_filters():
    events = [
        # Outro endereço: sequência completa que NÃO pode virar sessão.
        adv(OTHER_ADDR, 0x24, weight=9000),
        adv(OTHER_ADDR, 0xA4, weight=0, unit=6),
        # Configurado: instável -> estável -> BIA tardia -> removido.
        adv(ADDR, 0x04, weight=13000),
        adv(ADDR, 0x24),
        adv(ADDR, 0x26, impedance=410),
        adv(ADDR, 0xA4, weight=0, unit=6),
        # UUID errado no endereço certo: ignorado.
        adv(ADDR, 0x24, weight=9000),
    ]
    # O último anúncio entra com UUID de outro serviço.
    dev, _ = events[-1]
    events[-1] = (dev, FakeAdvertisement(packet(0x24, weight=9000), uuid="0000180f-0000-1000-8000-00805f9b34fb"))

    async def scenario():
        collector = Collector(
            routes=[route(ADDR)],
            scanner_factory=lambda cb: FakeScanner(cb, events),
        )
        await collector.start()
        await asyncio.sleep(0.3)
        assert collector.snapshot().state == "scanning"
        await collector.stop()
        return collector

    collector = asyncio.run(scenario())
    assert len(collector.completed_sessions) == 1
    s = collector.completed_sessions[0]
    assert s.weight_kg == 80.0
    assert s.impedance_ohm == 410
    assert collector.snapshot().last_capture_at == s.measured_at


def test_collector_not_configured_without_address():
    async def scenario():
        collector = Collector(routes=())
        await collector.start()
        state = collector.snapshot().state
        await collector.stop()
        return state

    assert asyncio.run(scenario()) == "not_configured"


def test_collector_disabled_never_scans():
    called = []

    def factory(cb):
        called.append(True)
        return FakeScanner(cb, [])

    async def scenario():
        collector = Collector(routes=[route(ADDR)], enabled=False, scanner_factory=factory)
        await collector.start()
        state = collector.snapshot().state
        await collector.stop()
        return state

    assert asyncio.run(scenario()) == "stopped"
    assert called == []


def test_scanner_failure_retries_without_raising():
    async def scenario():
        collector = Collector(
            routes=[route(ADDR)],
            scanner_factory=lambda cb: FailingScanner(cb),
            retry_base_s=0.01,
        )
        await collector.start()
        await asyncio.sleep(0.15)
        snap = collector.snapshot()
        await collector.stop()
        return snap

    snap = asyncio.run(scenario())
    assert snap.state == "retrying"
    assert "bluetooth off" in (snap.error or "")


def _session_events():
    return [
        adv(ADDR, 0x04, weight=13000),
        adv(ADDR, 0x24),
        adv(ADDR, 0x26, impedance=410),
        adv(ADDR, 0xA4, weight=0, unit=6),
    ]


def test_collector_persists_sessions_via_sink_and_survives_restart(tmp_path):
    db_path = str(tmp_path / "app.db")
    store = Store(db_path)
    store.migrate()
    user = store.create_user(
        username="jean",
        display_name="Jean",
        password_hash="x",
        session_secret="y",
        role="admin",
    )
    profile_id = store.profile_id_for_user(user["id"])
    device = store.create_device(profile_id, ble_address=ADDR)

    def sink(s, rt):
        store.insert_session(
            s, profile_id=rt.profile_id, device_id=rt.device_id, timezone_name="UTC"
        )

    async def scenario():
        collector = Collector(
            routes=[route(ADDR, profile_id, device["id"])],
            scanner_factory=lambda cb: FakeScanner(cb, _session_events()),
            on_session=sink,
        )
        await collector.start()
        await asyncio.sleep(0.3)
        await collector.stop()
        return collector

    collector = asyncio.run(scenario())
    assert len(collector.completed_sessions) == 1
    rows = store.list_measurements()
    assert len(rows) == 1
    assert rows[0]["session_id"] == collector.completed_sessions[0].session_id
    assert rows[0]["source"] == "ble"

    # "Restart": novo Store sobre o mesmo arquivo enxerga a sessão.
    reopened = Store(db_path)
    reopened.migrate()
    assert len(reopened.list_measurements()) == 1


def test_sink_failure_does_not_kill_collector():
    def bad_sink(s, rt):
        raise RuntimeError("disk full")

    async def scenario():
        collector = Collector(
            routes=[route(ADDR)],
            scanner_factory=lambda cb: FakeScanner(cb, _session_events()),
            on_session=bad_sink,
        )
        await collector.start()
        await asyncio.sleep(0.3)
        snap = collector.snapshot()
        count = len(collector.completed_sessions)
        await collector.stop()
        return snap, count

    snap, count = asyncio.run(scenario())
    assert count == 1  # sessão segue em memória
    assert snap.state == "scanning"
    assert "persistência" in (snap.error or "")


def test_two_scales_route_to_different_owners():
    events = [
        adv(ADDR, 0x04, weight=13000),
        adv(ADDR2, 0x04, weight=11000),
        adv(ADDR, 0x24),
        adv(ADDR2, 0x24, weight=11000),
        adv(ADDR, 0x26, impedance=410),
        adv(ADDR2, 0x26, weight=11000, impedance=500),
        adv(ADDR2, 0xA4, weight=0, unit=6),  # fecha B primeiro (55 kg)
        adv(ADDR, 0xA4, weight=0, unit=6),   # fecha A (80 kg)
    ]
    received = []

    async def scenario():
        collector = Collector(
            routes=[route(ADDR, 1, 7), route(ADDR2, 2, 8)],
            scanner_factory=lambda cb: FakeScanner(cb, events),
            on_session=lambda s, rt: received.append((s, rt)),
        )
        await collector.start()
        await asyncio.sleep(0.3)
        await collector.stop()
        return collector

    collector = asyncio.run(scenario())
    assert [(s.weight_kg, rt.profile_id) for s, rt in received] == [(55.0, 2), (80.0, 1)]
    assert len(collector.completed_sessions) == 2


def test_discovery_collects_unknown_scale_candidates():
    new_addr = "02:00:00:00:00:77"
    events = [
        adv(new_addr, 0x24),          # candidato desconhecido, peso estável
        adv(ADDR, 0x24),              # registrada: não vira candidata
    ]

    async def scenario():
        collector = Collector(
            routes=[route(ADDR)],
            scanner_factory=lambda cb: FakeScanner(cb, events),
        )
        await collector.start()
        await collector.start_discovery(30.0)
        await asyncio.sleep(0.3)
        snap = collector.discovery_snapshot()
        await collector.stop()
        return snap

    snap = asyncio.run(scenario())
    assert snap["active"] is True
    assert [c["address"] for c in snap["candidates"]] == [new_addr]
    assert snap["candidates"][0]["stable_seen"] is True


def test_set_devices_applies_at_runtime():
    received = []

    async def scenario():
        collector = Collector(
            routes=(),
            scanner_factory=lambda cb: FakeScanner(cb, []),
            on_session=lambda s, rt: received.append((s, rt)),
        )
        await collector.start()
        collector.set_devices([route(ADDR2, 2, 8)])
        dev, adv_stable = adv(ADDR2, 0x24, weight=11000)
        _, adv_removed = adv(ADDR2, 0xA4, weight=0, unit=6)
        collector._on_detection(dev, adv_stable)
        collector._on_detection(dev, adv_removed)
        await asyncio.sleep(0.3)
        await collector.stop()
        return collector

    collector = asyncio.run(scenario())
    assert len(collector.completed_sessions) == 1
    assert received[0][1].profile_id == 2
    assert received[0][0].weight_kg == 55.0

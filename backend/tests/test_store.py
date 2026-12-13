from datetime import datetime, timezone

import pytest

from app.ble import CompletedSession
from app.store import ConflictError, NotFoundError, Store


@pytest.fixture()
def store(tmp_path):
    s = Store(str(tmp_path / "app.db"))
    s.migrate()
    s.create_user(
        username="jean",
        display_name="Jean",
        password_hash="x",
        session_secret="y",
        role="admin",
    )
    return s


def session(sid, when, weight=80.0, impedance=410, raw="aabb"):
    return CompletedSession(
        session_id=sid,
        measured_at=when,
        weight_kg=weight,
        impedance_ohm=impedance,
        raw_payload_hex=raw,
        rssi_dbm=-65,
        ended_reason="removed",
    )


def at(day_hhmm):
    return datetime.fromisoformat(day_hhmm).replace(tzinfo=timezone.utc)


def test_insert_session_official_first_extra_rest(store):
    a = store.insert_session(session("s1", at("2026-01-01T12:00:00")), timezone_name="UTC")
    b = store.insert_session(session("s2", at("2026-01-01T13:00:00")), timezone_name="UTC")
    c = store.insert_session(session("s3", at("2026-01-02T12:00:00")), timezone_name="UTC")
    assert (a["classification"], b["classification"], c["classification"]) == (
        "official",
        "extra",
        "official",
    )
    assert a["source"] == "ble"
    assert a["local_day"] == "2026-01-01"
    # Fase 4: estimativas existem, mas sem perfil configurado ficam indisponíveis.
    assert a["estimates"][0]["metric_key"] == "bmi"
    assert a["estimates"][0]["reason"] == "missing_height"


def test_insert_session_idempotent_by_session_id(store):
    first = store.insert_session(
        session("s1", at("2026-01-01T12:00:00"), raw="orig"), timezone_name="UTC"
    )
    again = store.insert_session(
        session("s1", at("2026-01-01T12:00:00"), weight=99.0, raw="changed"),
        timezone_name="UTC",
    )
    assert again["id"] == first["id"]
    assert again["weight_kg"] == 80.0
    assert store.get_measurement(first["id"], detail=True)["raw_payload_hex"] == "orig"
    assert len(store.list_measurements()) == 1


def test_local_day_uses_timezone(store):
    a = store.insert_session(session("s1", at("2026-01-01T02:00:00")), timezone_name="America/Sao_Paulo")
    b = store.insert_session(session("s2", at("2026-01-01T15:00:00")), timezone_name="America/Sao_Paulo")
    assert a["local_day"] == "2025-12-31"
    assert b["local_day"] == "2026-01-01"
    assert a["classification"] == "official"
    assert b["classification"] == "official"  # dias locais diferentes


def test_manual_explicit_official_conflict(store):
    store.create_manual(weight_kg=80.0, measured_at=at("2026-01-01T12:00:00"), timezone_name="UTC")
    with pytest.raises(ConflictError):
        store.create_manual(
            weight_kg=81.0,
            measured_at=at("2026-01-01T13:00:00"),
            timezone_name="UTC",
            classification="official",
        )
    extra = store.create_manual(
        weight_kg=81.0,
        measured_at=at("2026-01-01T13:00:00"),
        timezone_name="UTC",
        classification="extra",
    )
    assert extra["classification"] == "extra"
    assert extra["source"] == "manual"


def test_reclassify_swaps_official(store):
    a = store.create_manual(weight_kg=80.0, measured_at=at("2026-01-01T12:00:00"), timezone_name="UTC")
    b = store.create_manual(weight_kg=81.0, measured_at=at("2026-01-01T13:00:00"), timezone_name="UTC")
    assert b["classification"] == "extra"
    swapped = store.update_measurement(b["id"], {"classification": "official"})
    assert swapped["classification"] == "official"
    assert store.get_measurement(a["id"])["classification"] == "extra"
    officials = [m for m in store.list_measurements() if m["classification"] == "official"]
    assert len(officials) == 1


def test_delete_official_does_not_promote(store):
    a = store.create_manual(weight_kg=80.0, measured_at=at("2026-01-01T12:00:00"), timezone_name="UTC")
    b = store.create_manual(weight_kg=81.0, measured_at=at("2026-01-01T13:00:00"), timezone_name="UTC")
    store.delete_measurement(a["id"])
    assert store.get_measurement(b["id"])["classification"] == "extra"


def test_ble_measurement_immutable_except_classification(store):
    ble = store.insert_session(session("s1", at("2026-01-01T12:00:00")), timezone_name="UTC")
    with pytest.raises(ConflictError):
        store.update_measurement(ble["id"], {"weight_kg": 79.0})
    ok = store.update_measurement(ble["id"], {"classification": "extra"})
    assert ok["classification"] == "extra"


def test_update_manual_fields_and_day(store):
    m = store.create_manual(weight_kg=80.0, measured_at=at("2026-01-01T12:00:00"), timezone_name="UTC")
    updated = store.update_measurement(
        m["id"],
        {"weight_kg": 81.5, "impedance_ohm": 500, "measured_at": at("2026-01-02T12:00:00")},
    )
    assert updated["weight_kg"] == 81.5
    assert updated["impedance_ohm"] == 500
    assert updated["local_day"] == "2026-01-02"


def test_missing_measurement_raises_not_found(store):
    with pytest.raises(NotFoundError):
        store.get_measurement("nope")
    with pytest.raises(NotFoundError):
        store.update_measurement("nope", {"classification": "extra"})
    with pytest.raises(NotFoundError):
        store.delete_measurement("nope")


def test_list_order_and_filters(store):
    store.create_manual(weight_kg=80.0, measured_at=at("2026-01-01T12:00:00"), timezone_name="UTC")
    store.create_manual(weight_kg=81.0, measured_at=at("2026-01-02T12:00:00"), timezone_name="UTC")
    store.create_manual(weight_kg=82.0, measured_at=at("2026-01-02T13:00:00"), timezone_name="UTC")
    all_rows = store.list_measurements()
    assert [m["weight_kg"] for m in all_rows] == [82.0, 81.0, 80.0]  # DESC por medição
    assert len(store.list_measurements(classification="official")) == 2
    ranged = store.list_measurements(day_from="2026-01-02", day_to="2026-01-02")
    assert len(ranged) == 2
    page = store.list_measurements(limit=1, offset=1)
    assert [m["weight_kg"] for m in page] == [81.0]


def test_session_links_device(store):
    profile_id = store.profile_id_for_user(1)
    device = store.create_device(profile_id, ble_address="02:00:00:00:00:01")
    m = store.insert_session(
        session("s1", at("2026-01-01T12:00:00")),
        timezone_name="UTC",
        device_id=device["id"],
    )
    assert m["device_id"] == device["id"]
    assert store.list_devices(profile_id)[0]["ble_address"] == "02:00:00:00:00:01"

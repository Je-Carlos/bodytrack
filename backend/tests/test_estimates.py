from datetime import datetime, timezone

import pytest

from app.ble import CompletedSession
from app.store import Store


def make_store(tmp_path, **kw):
    s = Store(str(tmp_path / "app.db"), **kw)
    s.migrate()
    s.create_user(
        username="jean",
        display_name="Jean",
        password_hash="x",
        session_secret="y",
        role="admin",
    )
    return s


def configure_profile(store, height=175.0):
    store.upsert_profile(
        {
            "height_cm": height,
            "birth_date": "2001-01-01",
            "sex_parameter": "male",
            "timezone": "UTC",
        }
    )


def session(sid="s1", impedance=410):
    return CompletedSession(
        session_id=sid,
        measured_at=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
        weight_kg=80.0,
        impedance_ohm=impedance,
        raw_payload_hex="aabb",
        rssi_dbm=-65,
        ended_reason="removed",
    )


def estimates_by_key(measurement):
    return {e["metric_key"]: e for e in measurement["estimates"]}


def test_insert_session_creates_bmi_ree_and_disabled_wu(tmp_path):
    store = make_store(tmp_path)
    configure_profile(store)
    m = store.insert_session(session(), timezone_name="UTC")
    est = estimates_by_key(m)
    assert est["bmi"]["value"] == pytest.approx(26.122448979591837)
    assert est["bmi"]["status"] == "ok"
    assert est["bmi"]["inputs"] == {"weight_kg": 80.0, "height_cm": 175.0}
    assert est["ree"]["value"] == pytest.approx(1773.75)
    for key in ("fat_free_mass_kg", "fat_mass_kg", "body_fat_pct"):
        assert est[key]["status"] == "unavailable"
        assert est[key]["reason"] == "experimental_disabled"
        assert est[key]["value"] is None


def test_no_profile_unavailable_reasons(tmp_path):
    store = make_store(tmp_path)
    m = store.insert_session(session(), timezone_name="UTC")
    est = estimates_by_key(m)
    assert est["bmi"]["reason"] == "missing_height"
    assert est["ree"]["reason"] == "missing_height"
    assert est["fat_free_mass_kg"]["reason"] == "experimental_disabled"


def test_enabled_wu_store_computes_experimental(tmp_path):
    store = make_store(tmp_path, enable_wu_experimental=True)
    configure_profile(store)
    m = store.create_manual(
        weight_kg=80.0,
        impedance_ohm=410,
        measured_at=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
        timezone_name="UTC",
    )
    est = estimates_by_key(m)
    assert est["fat_free_mass_kg"]["status"] == "experimental"
    assert est["fat_free_mass_kg"]["value"] == pytest.approx(63.52987804878049)
    assert est["body_fat_pct"]["value"] == pytest.approx(20.58765243902439)


def test_enabled_wu_missing_impedance(tmp_path):
    store = make_store(tmp_path, enable_wu_experimental=True)
    configure_profile(store)
    m = store.create_manual(
        weight_kg=80.0,
        impedance_ohm=None,
        measured_at=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
        timezone_name="UTC",
    )
    est = estimates_by_key(m)
    assert est["bmi"]["status"] == "ok"
    assert est["fat_free_mass_kg"]["reason"] == "missing_impedance"


def test_snapshot_frozen_after_profile_edit(tmp_path):
    store = make_store(tmp_path)
    configure_profile(store, height=175.0)
    m = store.create_manual(
        weight_kg=80.0,
        measured_at=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
        timezone_name="UTC",
    )
    configure_profile(store, height=190.0)  # perfil muda depois
    est = estimates_by_key(store.get_measurement(m["id"]))
    assert est["bmi"]["value"] == pytest.approx(26.122448979591837)
    assert est["bmi"]["inputs"]["height_cm"] == 175.0


def test_manual_patch_recalculates_estimates(tmp_path):
    store = make_store(tmp_path)
    configure_profile(store)
    m = store.create_manual(
        weight_kg=80.0,
        impedance_ohm=410,
        measured_at=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
        timezone_name="UTC",
    )
    updated = store.update_measurement(m["id"], {"weight_kg": 90.0})
    est = estimates_by_key(updated)
    assert est["bmi"]["value"] == pytest.approx(90 / 1.75**2)
    assert est["bmi"]["inputs"]["weight_kg"] == 90.0


def test_classification_patch_does_not_recalculate(tmp_path):
    store = make_store(tmp_path)
    configure_profile(store, height=175.0)
    m = store.create_manual(
        weight_kg=80.0,
        measured_at=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
        timezone_name="UTC",
    )
    configure_profile(store, height=190.0)
    updated = store.update_measurement(m["id"], {"classification": "extra"})
    est = estimates_by_key(updated)
    assert est["bmi"]["value"] == pytest.approx(26.122448979591837)
    assert est["bmi"]["inputs"]["height_cm"] == 175.0


def test_manual_patch_date_recalculates_age(tmp_path):
    store = make_store(tmp_path)
    configure_profile(store)  # nascimento 2001-01-01, masculino, 175 cm
    m = store.create_manual(
        weight_kg=80.0,
        measured_at=datetime(2025, 12, 31, 12, 0, tzinfo=timezone.utc),
        timezone_name="UTC",
    )
    # Aos 24 anos: 800 + 1093.75 - 120 + 5 = 1778.75
    assert estimates_by_key(m)["ree"]["value"] == pytest.approx(1778.75)
    updated = store.update_measurement(
        m["id"], {"measured_at": datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)}
    )
    # Aos 25 anos: 1773.75
    assert estimates_by_key(updated)["ree"]["value"] == pytest.approx(1773.75)
    assert updated["local_day"] == "2026-01-01"

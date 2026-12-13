from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.store import Store

WHEN = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


def make_store(tmp_path, **kw):
    s = Store(str(tmp_path / "app.db"), **kw)
    s.migrate()
    if s.get_user_by_username("jean") is None:
        s.create_user(
            username="jean",
            display_name="Jean",
            password_hash="x",
            session_secret="y",
            role="admin",
        )
    s.upsert_profile(
        {
            "height_cm": 175.0,
            "birth_date": "2001-01-01",
            "sex_parameter": "male",
            "timezone": "UTC",
        }
    )
    return s


def manual(store, day=1):
    return store.create_manual(
        weight_kg=80.0,
        impedance_ohm=410,
        measured_at=datetime(2026, 1, day, 12, 0, tzinfo=timezone.utc),
        timezone_name="UTC",
    )


def wu_of(measurement):
    return next(e for e in measurement["estimates"] if e["metric_key"] == "body_fat_pct")


def test_env_default_used_when_unset(tmp_path):
    store = make_store(tmp_path, enable_wu_experimental=True)
    enabled, source = store.wu_experimental_enabled()
    assert (enabled, source) == (True, "environment")
    assert wu_of(manual(store))["status"] == "experimental"


def test_toggle_persists_and_applies_to_new_records(tmp_path):
    store = make_store(tmp_path)  # env desligado por padrão
    assert store.wu_experimental_enabled() == (False, "environment")
    assert wu_of(manual(store, day=1))["reason"] == "experimental_disabled"

    store.set_wu_experimental(True)
    assert store.wu_experimental_enabled() == (True, "saved")
    assert wu_of(manual(store, day=2))["status"] == "experimental"
    # O registro anterior não é recalculado.
    first = store.list_measurements()[1]
    assert wu_of(first)["reason"] == "experimental_disabled"

    # "Restart": nova instância sobre o mesmo banco enxerga a preferência.
    reopened = make_store(tmp_path)
    assert reopened.wu_experimental_enabled() == (True, "saved")
    assert wu_of(manual(reopened, day=3))["status"] == "experimental"

    reopened.set_wu_experimental(False)
    assert reopened.wu_experimental_enabled() == (False, "saved")
    assert wu_of(manual(reopened, day=4))["reason"] == "experimental_disabled"


def test_saved_false_overrides_env_true(tmp_path):
    store = make_store(tmp_path, enable_wu_experimental=True)
    store.set_wu_experimental(False)
    assert store.wu_experimental_enabled() == (False, "saved")


@pytest.fixture()
def api_client(tmp_path):
    s = Settings(
        test_mode=True,
        db_path=str(tmp_path / "app.db"),
        static_dir=str(tmp_path / "sem-dist"),
    )
    with TestClient(create_app(s)) as c:
        assert (
            c.post("/api/v1/auth/setup", json={"username": "jean", "display_name": "Jean", "password": "senha-de-teste-123"}).status_code
            == 201
        )
        c.put(
            "/api/v1/profile",
            json={
                "height_cm": 175.0,
                "birth_date": "2001-01-01",
                "sex_parameter": "male",
                "timezone": "UTC",
            },
        )
        yield c


def test_api_wu_setting_default_and_toggle(api_client):
    r = api_client.get("/api/v1/settings/wu")
    assert r.status_code == 200
    assert r.json()["enabled"] is False
    assert r.json()["source"] == "environment"

    r = api_client.put("/api/v1/settings/wu", json={"enabled": True})
    assert r.status_code == 200
    assert r.json() == {
        "enabled": True,
        "source": "saved",
        "model": "WU_FOOT_TO_FOOT_2015",
    }

    m = api_client.post(
        "/api/v1/measurements",
        json={
            "weight_kg": 80.0,
            "impedance_ohm": 410,
            "measured_at": "2026-01-01T15:00:00Z",
            "timezone": "UTC",
        },
    ).json()
    bf = next(e for e in m["estimates"] if e["metric_key"] == "body_fat_pct")
    assert bf["status"] == "experimental"
    assert bf["value"] == pytest.approx(20.58765243902439)

    # Desligar também vale na hora, sem restart.
    assert api_client.put("/api/v1/settings/wu", json={"enabled": False}).json()["enabled"] is False
    m2 = api_client.post(
        "/api/v1/measurements",
        json={
            "weight_kg": 80.0,
            "impedance_ohm": 410,
            "measured_at": "2026-01-02T15:00:00Z",
            "timezone": "UTC",
        },
    ).json()
    bf2 = next(e for e in m2["estimates"] if e["metric_key"] == "body_fat_pct")
    assert bf2["reason"] == "experimental_disabled"


def test_api_wu_setting_requires_auth(tmp_path):
    s = Settings(
        test_mode=True,
        db_path=str(tmp_path / "app.db"),
        static_dir=str(tmp_path / "sem-dist"),
        enable_wu_experimental=True,
    )
    with TestClient(create_app(s)) as c:
        assert c.get("/api/v1/settings/wu").status_code == 401
        assert c.put("/api/v1/settings/wu", json={"enabled": True}).status_code == 401

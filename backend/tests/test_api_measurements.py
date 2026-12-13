from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.ble import CompletedSession
from app.config import Settings
from app.main import create_app


@pytest.fixture()
def api(tmp_path):
    s = Settings(
        test_mode=True,
        db_path=str(tmp_path / "app.db"),
        static_dir=str(tmp_path / "sem-dist"),
    )
    app = create_app(s)
    with TestClient(app) as c:
        assert (
            c.post("/api/v1/auth/setup", json={"username": "jean", "display_name": "Jean", "password": "senha-de-teste-123"}).status_code
            == 201
        )
        yield c, app


def post_manual(client, weight=80.0, when="2026-01-01T15:00:00Z", **extra):
    payload = {"weight_kg": weight, "measured_at": when, **extra}
    return client.post("/api/v1/measurements", json=payload)


def test_manual_post_get_list(api):
    client, _ = api
    r = post_manual(client)
    assert r.status_code == 201
    body = r.json()
    assert body["source"] == "manual"
    assert body["classification"] == "official"
    assert body["local_day"] == "2026-01-01"
    assert len(body["estimates"]) == 5
    assert body["estimates"][0]["reason"] == "missing_height"

    detail = client.get(f"/api/v1/measurements/{body['id']}")
    assert detail.status_code == 200
    assert detail.json()["raw_payload_hex"] is None

    listing = client.get("/api/v1/measurements")
    assert listing.status_code == 200
    assert [m["id"] for m in listing.json()] == [body["id"]]


def test_profile_get_put_and_validation(api):
    client, _ = api
    r = client.get("/api/v1/profile")
    assert r.status_code == 200
    assert r.json()["height_cm"] is None
    assert r.json()["timezone"] == "America/Sao_Paulo"

    r = client.put(
        "/api/v1/profile",
        json={
            "height_cm": 175.0,
            "birth_date": "2000-06-15",
            "sex_parameter": "male",
            "timezone": "UTC",
        },
    )
    assert r.status_code == 200
    assert r.json()["height_cm"] == 175.0
    assert r.json()["birth_date"] == "2000-06-15"

    assert client.put("/api/v1/profile", json={"timezone": "Marte/Olympus"}).status_code == 422
    assert client.put("/api/v1/profile", json={"height_cm": -1}).status_code == 422


def test_devices_list_create(api):
    client, _ = api
    r = client.get("/api/v1/devices")
    assert r.status_code == 200
    assert r.json() == []

    r = client.post(
        "/api/v1/devices",
        json={"ble_address": "02:00:00:00:00:01", "label": "Banheiro", "enabled": True},
    )
    assert r.status_code == 201
    body = r.json()
    assert body["ble_address"] == "02:00:00:00:00:01"
    assert body["protocol"] == "xiaomi_mibfs_v1"

    listing = client.get("/api/v1/devices").json()
    assert [d["id"] for d in listing] == [body["id"]]

    assert client.post("/api/v1/devices", json={"ble_address": "xyz"}).status_code == 422


def test_patch_reclassify_swap_and_delete(api):
    client, _ = api
    a = post_manual(client, 80.0).json()
    b = post_manual(client, 81.0, "2026-01-01T16:00:00Z").json()
    assert b["classification"] == "extra"

    r = client.patch(f"/api/v1/measurements/{b['id']}", json={"classification": "official"})
    assert r.status_code == 200
    assert r.json()["classification"] == "official"
    assert client.get(f"/api/v1/measurements/{a['id']}").json()["classification"] == "extra"

    assert client.delete(f"/api/v1/measurements/{b['id']}").status_code == 204
    assert client.get(f"/api/v1/measurements/{b['id']}").status_code == 404
    # Sem promoção silenciosa: a outra continua extra.
    assert client.get(f"/api/v1/measurements/{a['id']}").json()["classification"] == "extra"


def test_patch_ble_weight_conflict(api):
    client, app = api
    ble = app.state.store.insert_session(
        CompletedSession(
            session_id="s-ble",
            measured_at=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
            weight_kg=80.0,
            impedance_ohm=410,
            raw_payload_hex="aabb",
            rssi_dbm=-65,
            ended_reason="removed",
        ),
        timezone_name="UTC",
    )
    r = client.patch(f"/api/v1/measurements/{ble['id']}", json={"weight_kg": 79.0})
    assert r.status_code == 409
    r = client.patch(f"/api/v1/measurements/{ble['id']}", json={"classification": "extra"})
    assert r.status_code == 200


def test_patch_manual_weight(api):
    client, _ = api
    m = post_manual(client, 80.0).json()
    r = client.patch(f"/api/v1/measurements/{m['id']}", json={"weight_kg": 79.5, "impedance_ohm": 500})
    assert r.status_code == 200
    assert r.json()["weight_kg"] == 79.5
    assert r.json()["impedance_ohm"] == 500


def test_validation_errors(api):
    client, _ = api
    assert post_manual(client, 0).status_code == 422
    assert post_manual(client, 80.0, impedance_ohm=0).status_code == 422
    assert post_manual(client, 80.0, impedance_ohm=3000).status_code == 422
    assert post_manual(client, 80.0, classification="bogus").status_code == 422


def test_missing_404_and_list_filters(api):
    client, _ = api
    assert client.get("/api/v1/measurements/nope").status_code == 404
    assert client.delete("/api/v1/measurements/nope").status_code == 404

    post_manual(client, 80.0, "2026-01-01T15:00:00Z")
    post_manual(client, 81.0, "2026-01-03T15:00:00Z")
    officials = client.get("/api/v1/measurements", params={"classification": "official"})
    assert len(officials.json()) == 2
    ranged = client.get(
        "/api/v1/measurements", params={"from": "2026-01-03", "to": "2026-01-03"}
    )
    assert len(ranged.json()) == 1
    assert ranged.json()[0]["weight_kg"] == 81.0
    by_source = client.get("/api/v1/measurements", params={"source": "manual"})
    assert len(by_source.json()) == 2
    assert client.get("/api/v1/measurements", params={"source": "ble"}).json() == []


def _configure_fixture_profile(client):
    r = client.put(
        "/api/v1/profile",
        json={
            "height_cm": 175.0,
            "birth_date": "2001-01-01",
            "sex_parameter": "male",
            "timezone": "UTC",
        },
    )
    assert r.status_code == 200


def test_post_manual_with_profile_returns_estimates(api):
    client, _ = api
    _configure_fixture_profile(client)
    body = post_manual(client, 80.0, "2026-01-01T15:00:00Z", impedance_ohm=410).json()
    est = {e["metric_key"]: e for e in body["estimates"]}
    assert est["bmi"]["value"] == pytest.approx(26.122448979591837)
    assert est["ree"]["value"] == pytest.approx(1773.75)
    assert est["fat_free_mass_kg"]["reason"] == "experimental_disabled"

    detail = client.get(f"/api/v1/measurements/{body['id']}").json()
    assert est["bmi"]["inputs"]["height_cm"] == 175.0
    assert detail["estimates"][0]["metric_key"] == "bmi"


def test_wu_enabled_via_settings(tmp_path):
    s = Settings(
        test_mode=True,
        db_path=str(tmp_path / "app.db"),
        static_dir=str(tmp_path / "sem-dist"),
        enable_wu_experimental=True,
    )
    with TestClient(create_app(s)) as client:
        assert (
            client.post(
                "/api/v1/auth/setup", json={"username": "jean", "display_name": "Jean", "password": "senha-de-teste-123"}
            ).status_code
            == 201
        )
        _configure_fixture_profile(client)
        body = post_manual(client, 80.0, "2026-01-01T15:00:00Z", impedance_ohm=410).json()
    est = {e["metric_key"]: e for e in body["estimates"]}
    assert est["fat_free_mass_kg"]["status"] == "experimental"
    assert est["fat_free_mass_kg"]["value"] == pytest.approx(63.52987804878049)

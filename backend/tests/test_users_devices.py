import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

ADMIN = {"username": "jean", "display_name": "Jean", "password": "senha-admin-123"}
MARIA_PW = "senha-maria-123"


@pytest.fixture()
def client(tmp_path):
    s = Settings(
        test_mode=True,
        db_path=str(tmp_path / "app.db"),
        static_dir=str(tmp_path / "sem-dist"),
    )
    with TestClient(create_app(s)) as c:
        assert c.post("/api/v1/auth/setup", json=ADMIN).status_code == 201
        yield c


def login(client, username, password):
    client.post("/api/v1/auth/logout")
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200
    return r.json()["user"]


def create_user(client, username="maria", password=MARIA_PW):
    r = client.post(
        "/api/v1/users",
        json={"username": username, "display_name": username.title(), "password": password},
    )
    assert r.status_code == 201, r.text
    return r.json()


def post_manual(client, weight=70.0, when="2026-01-01T15:00:00Z"):
    r = client.post(
        "/api/v1/measurements",
        json={"weight_kg": weight, "measured_at": when, "timezone": "UTC"},
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_admin_creates_user_who_has_own_empty_profile(client):
    maria = create_user(client)
    assert maria["role"] == "user"
    assert maria["username"] == "maria"

    login(client, "maria", MARIA_PW)
    profile = client.get("/api/v1/profile").json()
    assert profile["height_cm"] is None
    assert profile["user_id"] == maria["id"]

    mine = post_manual(client, 65.0)
    assert mine["classification"] == "official"

    # Admin não vê a medição da Maria na própria lista.
    login(client, "jean", ADMIN["password"])
    assert client.get("/api/v1/measurements").json() == []


def test_non_admin_cannot_manage_users_or_backup(client):
    create_user(client)
    login(client, "maria", MARIA_PW)
    assert client.get("/api/v1/users").status_code == 403
    assert (
        client.post(
            "/api/v1/users",
            json={"username": "eve", "password": "senha-eve-12345"},
        ).status_code
        == 403
    )
    assert client.get("/api/v1/backup").status_code == 403


def test_duplicate_username_case_insensitive(client):
    create_user(client, username="Maria")
    r = client.post(
        "/api/v1/users",
        json={"username": "MARIA", "password": "outra-senha-123"},
    )
    assert r.status_code == 409


def test_measurement_isolation_between_users(client):
    create_user(client)
    login(client, "maria", MARIA_PW)
    maria_measurement = post_manual(client, 65.0)

    create_user_proxy = login(client, "jean", ADMIN["password"])
    assert create_user_proxy["username"] == "jean"
    eve = create_user(client, username="eve", password="senha-eve-12345")
    login(client, "eve", "senha-eve-12345")

    assert client.get("/api/v1/measurements").json() == []
    assert client.get(f"/api/v1/measurements/{maria_measurement['id']}").status_code == 404
    assert (
        client.patch(
            f"/api/v1/measurements/{maria_measurement['id']}",
            json={"classification": "extra"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/measurements/{maria_measurement['id']}").status_code == 404
    assert client.get("/api/v1/dashboard").json()["latest_official"] is None
    assert eve["username"] == "eve"


def test_disable_user_blocks_login_and_existing_session(client):
    maria = create_user(client)
    login(client, "maria", MARIA_PW)
    maria_cookie = client.cookies.get("bodytrack_session")
    assert maria_cookie

    login(client, "jean", ADMIN["password"])
    r = client.put(f"/api/v1/users/{maria['id']}", json={"enabled": False})
    assert r.status_code == 200
    assert r.json()["enabled"] is False

    client.cookies.set("bodytrack_session", maria_cookie)
    assert client.get("/api/v1/profile").status_code == 401
    assert (
        client.post(
            "/api/v1/auth/login", json={"username": "maria", "password": MARIA_PW}
        ).status_code
        == 401
    )


def test_admin_reset_password_invalidates_old_session(client):
    maria = create_user(client)
    login(client, "maria", MARIA_PW)
    maria_cookie = client.cookies.get("bodytrack_session")

    login(client, "jean", ADMIN["password"])
    r = client.put(
        f"/api/v1/users/{maria['id']}/password", json={"new_password": "nova-senha-999"}
    )
    assert r.status_code == 200

    client.cookies.set("bodytrack_session", maria_cookie)
    assert client.get("/api/v1/profile").status_code == 401
    assert (
        client.post(
            "/api/v1/auth/login", json={"username": "maria", "password": "nova-senha-999"}
        ).status_code
        == 200
    )


def test_admin_cannot_disable_self(client):
    me = client.get("/api/v1/auth/status").json()["user"]
    r = client.put(f"/api/v1/users/{me['id']}", json={"enabled": False})
    assert r.status_code == 409


def test_devices_ownership_duplicate_and_admin_transfer(client):
    admin_device = client.post(
        "/api/v1/devices", json={"ble_address": "02:00:00:00:00:01", "label": "Admin"}
    )
    assert admin_device.status_code == 201, admin_device.text
    admin_device = admin_device.json()

    maria = create_user(client)
    login(client, "maria", MARIA_PW)
    # Endereço já é de outra conta.
    dup = client.post("/api/v1/devices", json={"ble_address": "02:00:00:00:00:01"})
    assert dup.status_code == 409

    own = client.post(
        "/api/v1/devices", json={"ble_address": "02:00:00:00:00:02", "label": "Maria"}
    )
    assert own.status_code == 201
    own = own.json()
    assert [d["id"] for d in client.get("/api/v1/devices").json()] == [own["id"]]

    # Maria não enxerga a balança do admin nem por ID.
    assert (
        client.put(f"/api/v1/devices/{admin_device['id']}", json={"enabled": False}).status_code
        == 404
    )

    # Admin vê todas e pode transferir a da Maria para si.
    login(client, "jean", ADMIN["password"])
    assert len(client.get("/api/v1/devices").json()) == 2
    moved = client.put(
        f"/api/v1/devices/{own['id']}", json={"profile_id": admin_device["profile_id"]}
    )
    assert moved.status_code == 200
    assert moved.json()["profile_id"] == admin_device["profile_id"]


def test_device_invalid_mac_422(client):
    r = client.post("/api/v1/devices", json={"ble_address": "xyz"})
    assert r.status_code == 422


def test_discovery_conflict_in_test_mode(client):
    # Fixture roda em test_mode: coletor desligado -> descoberta indisponível.
    assert client.post("/api/v1/devices/discovery").status_code == 409
    snap = client.get("/api/v1/devices/discovery").json()
    assert snap["active"] is False
    assert snap["candidates"] == []


def test_export_only_own_measurements(client):
    post_manual(client, 80.0)
    create_user(client)
    login(client, "maria", MARIA_PW)
    post_manual(client, 65.0)
    rows = client.get("/api/v1/export?format=json").json()["measurements"]
    assert len(rows) == 1
    assert rows[0]["weight_kg"] == 65.0

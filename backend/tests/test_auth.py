import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

PASSWORD = "senha-de-teste-123"
SETUP = {"username": "jean", "display_name": "Jean", "password": PASSWORD}


@pytest.fixture()
def client(tmp_path):
    s = Settings(
        test_mode=True,
        db_path=str(tmp_path / "app.db"),
        static_dir=str(tmp_path / "sem-dist"),
    )
    with TestClient(create_app(s)) as c:
        yield c


def test_status_initially_not_initialized_or_authenticated(client):
    r = client.get("/api/v1/auth/status")
    assert r.status_code == 200
    assert r.json() == {"initialized": False, "authenticated": False, "user": None}
    # Saúde continua pública.
    assert client.get("/api/v1/status").status_code == 200


def test_protected_endpoints_require_auth(client):
    assert client.get("/api/v1/profile").status_code == 401
    assert client.get("/api/v1/measurements").status_code == 401
    assert client.get("/api/v1/dashboard").status_code == 401


def test_setup_weak_password_422(client):
    r = client.post(
        "/api/v1/auth/setup", json={"username": "jean", "password": "curta"}
    )
    assert r.status_code == 422


def test_setup_login_logout_flow(client):
    r = client.post("/api/v1/auth/setup", json=SETUP)
    assert r.status_code == 201
    body = r.json()
    assert body["initialized"] is True
    assert body["authenticated"] is True
    assert body["user"]["username"] == "jean"
    assert body["user"]["role"] == "admin"
    assert client.get("/api/v1/profile").status_code == 200

    # Setup repetido é conflito.
    assert client.post("/api/v1/auth/setup", json=SETUP).status_code == 409

    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/profile").status_code == 401

    assert (
        client.post(
            "/api/v1/auth/login", json={"username": "jean", "password": "errada-12345"}
        ).status_code
        == 401
    )
    r = client.post(
        "/api/v1/auth/login", json={"username": "jean", "password": PASSWORD}
    )
    assert r.status_code == 200
    assert client.get("/api/v1/profile").status_code == 200


def test_password_change_rotates_secret(client):
    client.post("/api/v1/auth/setup", json=SETUP)
    old_cookie = client.cookies.get("bodytrack_session")
    assert old_cookie

    r = client.put(
        "/api/v1/auth/password",
        json={"current_password": "errada-12345", "new_password": "nova-senha-456"},
    )
    assert r.status_code == 401

    r = client.put(
        "/api/v1/auth/password",
        json={"current_password": PASSWORD, "new_password": "nova-senha-456"},
    )
    assert r.status_code == 200
    assert client.get("/api/v1/profile").status_code == 200

    # A sessão antiga foi invalidada pela rotação do segredo.
    client.cookies.set("bodytrack_session", old_cookie)
    assert client.get("/api/v1/profile").status_code == 401

    assert (
        client.post(
            "/api/v1/auth/login", json={"username": "jean", "password": PASSWORD}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"username": "jean", "password": "nova-senha-456"},
        ).status_code
        == 200
    )

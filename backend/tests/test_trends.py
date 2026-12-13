import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture()
def client(tmp_path):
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
        yield c


def post(client, weight, day, hh="15:00:00"):
    r = client.post(
        "/api/v1/measurements",
        json={
            "weight_kg": weight,
            "measured_at": f"{day}T{hh}Z",
            "timezone": "UTC",
        },
    )
    assert r.status_code == 201
    return r.json()


@pytest.fixture()
def series(client):
    post(client, 80.0, "2026-01-01")
    post(client, 79.0, "2026-01-03")
    post(client, 78.5, "2026-01-08")
    return client


def test_dashboard_empty(client):
    r = client.get("/api/v1/dashboard")
    assert r.status_code == 200
    body = r.json()
    assert body["latest_official"] is None
    assert body["previous_official"] is None
    assert body["weight_change_kg"] is None
    assert body["trailing_7d_average_kg"] is None
    assert body["trailing_7d_days"] == 0
    assert body["collector"]["state"] == "not_configured"


def test_dashboard_latest_delta_trailing(series):
    body = series.get("/api/v1/dashboard").json()
    assert body["latest_official"]["weight_kg"] == 78.5
    assert body["latest_official"]["local_day"] == "2026-01-08"
    assert body["previous_official"]["weight_kg"] == 79.0
    assert body["weight_change_kg"] == pytest.approx(-0.5)
    # Janela [01-02 .. 01-08]: só 01-03 e 01-08 (01-01 ficou fora).
    assert body["trailing_7d_average_kg"] == pytest.approx(78.75)
    assert body["trailing_7d_days"] == 2


def test_dashboard_ignores_extra(series):
    latest_id = series.get("/api/v1/dashboard").json()["latest_official"]["id"]
    post(series, 95.0, "2026-01-08", "18:00:00")  # extra no mesmo dia
    body = series.get("/api/v1/dashboard").json()
    assert body["latest_official"]["id"] == latest_id


def test_trends_gaps_and_rolling_average(series):
    r = series.get("/api/v1/trends", params={"from": "2026-01-01", "to": "2026-01-08"})
    assert r.status_code == 200
    body = r.json()
    assert body["from"] == "2026-01-01"
    assert body["to"] == "2026-01-08"
    days = body["days"]
    assert [d["local_day"] for d in days] == ["2026-01-01", "2026-01-03", "2026-01-08"]
    assert days[0]["trailing_7d_average_kg"] == pytest.approx(80.0)
    assert days[0]["trailing_7d_days"] == 1
    assert days[1]["trailing_7d_average_kg"] == pytest.approx(79.5)
    assert days[1]["trailing_7d_days"] == 2
    assert days[2]["trailing_7d_average_kg"] == pytest.approx(78.75)
    assert days[2]["trailing_7d_days"] == 2


def test_trends_default_window_excludes_old_data(series):
    body = series.get("/api/v1/trends").json()
    assert body["days"] == []  # janela padrão: últimos 30 dias até hoje


def test_trends_only_official(series):
    post(series, 95.0, "2026-01-08", "18:00:00")  # extra
    days = series.get(
        "/api/v1/trends", params={"from": "2026-01-08", "to": "2026-01-08"}
    ).json()["days"]
    assert len(days) == 1
    assert days[0]["weight_kg"] == 78.5

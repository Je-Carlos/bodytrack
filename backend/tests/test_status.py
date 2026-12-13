from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.collector import CollectorSnapshot
from app.config import Settings
from app.main import create_app


def test_status_schema(client):
    r = client.get("/api/v1/status")
    assert r.status_code == 200
    body = r.json()
    # Schema exato: nenhum caminho/env vaza na resposta.
    assert set(body) == {"status", "version", "test_mode", "collector", "server_time_utc"}
    assert body["status"] == "ok"
    assert body["version"] == "0.1.0"
    assert body["test_mode"] is False
    assert set(body["collector"]) == {"state", "last_capture_at", "error"}
    assert body["collector"] == {
        "state": "not_configured",
        "last_capture_at": None,
        "error": None,
    }
    dt = datetime.fromisoformat(body["server_time_utc"].replace("Z", "+00:00"))
    assert dt.tzinfo is not None


def test_status_test_mode(tmp_path):
    s = Settings(
        test_mode=True,
        db_path=str(tmp_path / "t.db"),
        static_dir=str(tmp_path / "sem-dist"),
    )
    with TestClient(create_app(s)) as c:
        body = c.get("/api/v1/status").json()
    assert body["test_mode"] is True


def test_status_reflects_collector_snapshot(tmp_path):
    s = Settings(
        test_mode=True,
        db_path=str(tmp_path / "t.db"),
        static_dir=str(tmp_path / "sem-dist"),
        ble_device_address="02:00:00:00:00:01",
    )
    app = create_app(s)

    class FakeCollector:
        def snapshot(self):
            return CollectorSnapshot(
                state="scanning",
                last_capture_at=datetime(2026, 1, 1, 10, 0, 22, tzinfo=timezone.utc),
                error=None,
            )

    with TestClient(app) as c:
        app.state.collector = FakeCollector()
        body = c.get("/api/v1/status").json()
    assert body["collector"]["state"] == "scanning"
    assert body["collector"]["last_capture_at"].startswith("2026-01-01T10:00:22")


def test_lifespan_test_mode_does_not_scan(tmp_path):
    s = Settings(
        test_mode=True,
        db_path=str(tmp_path / "t.db"),
        static_dir=str(tmp_path / "sem-dist"),
        ble_device_address="02:00:00:00:00:01",
    )
    app = create_app(s)
    with TestClient(app):
        assert app.state.collector.snapshot().state == "not_configured"


def test_lifespan_without_address_is_not_configured(tmp_path):
    s = Settings(
        test_mode=False,
        db_path=str(tmp_path / "t.db"),
        static_dir=str(tmp_path / "sem-dist"),
    )
    app = create_app(s)
    with TestClient(app):
        assert app.state.collector.snapshot().state == "not_configured"

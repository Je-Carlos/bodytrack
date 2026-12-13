import csv
import io

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.store import Store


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


@pytest.fixture()
def seeded(client):
    client.put(
        "/api/v1/profile",
        json={
            "height_cm": 175.0,
            "birth_date": "2001-01-01",
            "sex_parameter": "male",
            "timezone": "UTC",
        },
    )
    for day, impedance in (("2026-01-01", 410), ("2026-01-02", None)):
        payload = {"weight_kg": 80.0, "measured_at": f"{day}T15:00:00Z", "timezone": "UTC"}
        if impedance:
            payload["impedance_ohm"] = impedance
        assert client.post("/api/v1/measurements", json=payload).status_code == 201
    return client


def test_export_json(seeded):
    r = seeded.get("/api/v1/export", params={"format": "json"})
    assert r.status_code == 200
    body = r.json()
    assert "exported_at" in body
    assert len(body["measurements"]) == 2
    est = {e["metric_key"]: e for e in body["measurements"][0]["estimates"]}
    assert est["bmi"]["value"] == pytest.approx(26.122448979591837)
    assert est["ree"]["value"] == pytest.approx(1773.75)
    assert est["bmi"]["inputs"]["height_cm"] == 175.0


def test_export_csv(seeded):
    r = seeded.get("/api/v1/export", params={"format": "csv"})
    assert r.status_code == 200
    assert "text/csv" in r.headers["content-type"]
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert len(rows) == 2
    assert float(rows[0]["bmi"]) == pytest.approx(26.122448979591837)
    assert float(rows[0]["ree"]) == pytest.approx(1773.75)
    assert rows[0]["weight_kg"] == "80.0"
    assert rows[0]["impedance_ohm"] == "410"
    assert rows[1]["impedance_ohm"] == ""


def test_export_csv_unavailable_is_empty(seeded):
    seeded.put(
        "/api/v1/profile",
        json={"height_cm": None, "birth_date": None, "sex_parameter": None, "timezone": "UTC"},
    )
    seeded.post(
        "/api/v1/measurements",
        json={"weight_kg": 81.0, "measured_at": "2026-01-03T15:00:00Z", "timezone": "UTC"},
    )
    rows = list(csv.DictReader(io.StringIO(seeded.get("/api/v1/export?format=csv").text)))
    assert rows[-1]["bmi"] == ""
    assert rows[-1]["ree"] == ""


def test_export_invalid_format_422(seeded):
    assert seeded.get("/api/v1/export", params={"format": "xml"}).status_code == 422


def test_export_requires_auth(tmp_path):
    s = Settings(
        test_mode=True,
        db_path=str(tmp_path / "app.db"),
        static_dir=str(tmp_path / "sem-dist"),
    )
    with TestClient(create_app(s)) as c:
        assert c.get("/api/v1/export?format=json").status_code == 401
        assert c.get("/api/v1/backup").status_code == 401


def test_backup_download_is_openable_sqlite(seeded, tmp_path):
    r = seeded.get("/api/v1/backup")
    assert r.status_code == 200
    assert r.content.startswith(b"SQLite format 3")
    dest = tmp_path / "copia.db"
    dest.write_bytes(r.content)
    rows = Store(str(dest)).list_measurements()
    assert len(rows) == 2

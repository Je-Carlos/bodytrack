import sqlite3

from app.db import connect, migrate
from app.store import Store

TABLES = {"profile", "device", "measurement", "estimate", "schema_version"}


def test_migrate_creates_tables(tmp_path):
    db = tmp_path / "app.db"
    migrate(str(db))
    conn = connect(str(db))
    try:
        names = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert TABLES <= names
        versions = [
            r[0] for r in conn.execute("SELECT version FROM schema_version ORDER BY version")
        ]
        assert versions == [1, 2, 3]
    finally:
        conn.close()


def test_migrate_idempotent_preserves_data(tmp_path):
    db = str(tmp_path / "app.db")
    migrate(db)
    store = Store(db)
    store.upsert_profile(
        {"height_cm": 175.0, "birth_date": "2000-01-01", "sex_parameter": "male", "timezone": "UTC"}
    )
    migrate(db)  # segunda vez: não pode falhar nem apagar
    assert store.get_profile()["height_cm"] == 175.0


def test_file_db_uses_wal_and_foreign_keys(tmp_path):
    db = str(tmp_path / "app.db")
    migrate(db)
    conn = connect(db)
    try:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    finally:
        conn.close()


def test_estimate_cascade_on_measurement_delete(tmp_path):
    db = str(tmp_path / "app.db")
    migrate(db)
    conn = connect(db)
    try:
        conn.execute(
            "INSERT INTO profile (id, timezone, created_at, updated_at) "
            "VALUES (1, 'UTC', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')"
        )
        conn.execute(
            "INSERT INTO measurement (id, profile_id, measured_at_utc, local_day, "
            "timezone_at_capture, weight_kg, source, classification, created_at, updated_at) "
            "VALUES ('m1', 1, '2026-01-01T12:00:00Z', '2026-01-01', 'UTC', 80.0, "
            "'manual', 'official', '2026-01-01T12:00:00Z', '2026-01-01T12:00:00Z')"
        )
        conn.execute(
            "INSERT INTO estimate (measurement_id, metric_key, model_id, model_version, "
            "value, unit, status, created_at) VALUES ('m1', 'bmi', 'BMI', 'V1', 26.1, "
            "'kg/m2', 'ok', '2026-01-01T12:00:00Z')"
        )
        conn.execute("DELETE FROM measurement WHERE id = 'm1'")
        count = conn.execute("SELECT COUNT(*) FROM estimate").fetchone()[0]
        assert count == 0
    finally:
        conn.close()


def test_profile_defaults_and_upsert(tmp_path):
    store = Store(str(tmp_path / "app.db"), default_timezone="America/Sao_Paulo")
    store.migrate()
    p = store.get_profile()
    assert p["height_cm"] is None
    assert p["timezone"] == "America/Sao_Paulo"

    updated = store.upsert_profile(
        {"height_cm": 180.0, "birth_date": None, "sex_parameter": "female", "timezone": "UTC"}
    )
    assert updated["height_cm"] == 180.0
    assert updated["sex_parameter"] == "female"
    assert updated["timezone"] == "UTC"
    # Singleton: segunda escrita atualiza a mesma linha.
    store.upsert_profile(
        {"height_cm": 181.0, "birth_date": None, "sex_parameter": None, "timezone": "UTC"}
    )
    assert store.get_profile()["height_cm"] == 181.0


def test_device_defaults_and_upsert(tmp_path):
    store = Store(str(tmp_path / "app.db"))
    store.migrate()
    d = store.get_device()
    assert d["ble_address"] is None
    assert d["enabled"] is True
    updated = store.upsert_device(
        {
            "ble_address": "02:00:00:00:00:01",
            "label": "Banheiro",
            "service_uuid": "0000181b-0000-1000-8000-00805f9b34fb",
            "enabled": False,
        }
    )
    assert updated["ble_address"] == "02:00:00:00:00:01"
    assert updated["enabled"] is False

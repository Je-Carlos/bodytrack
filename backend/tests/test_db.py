import sqlite3

from app.db import connect, migrate
from app.store import Store

TABLES = {
    "profile",
    "device",
    "measurement",
    "estimate",
    "schema_version",
    "app_user",
    "user_setting",
    "system_setting",
}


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
        assert versions == [1, 2, 3, 4]
    finally:
        conn.close()


def test_migrate_idempotent_preserves_data(tmp_path):
    db = str(tmp_path / "app.db")
    migrate(db)
    store = Store(db)
    store.create_user(
        username="jean",
        display_name="Jean",
        password_hash="x",
        session_secret="y",
        role="admin",
    )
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
            "INSERT INTO app_user (id, username, password_hash, session_secret, role, "
            "created_at, updated_at) VALUES (1, 'jean', 'x', 'y', 'admin', "
            "'2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')"
        )
        conn.execute(
            "INSERT INTO profile (id, user_id, timezone, created_at, updated_at) "
            "VALUES (1, 1, 'UTC', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')"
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
    store.create_user(
        username="jean",
        display_name="Jean",
        password_hash="x",
        session_secret="y",
        role="admin",
    )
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


def test_devices_create_list_and_routes(tmp_path):
    store = Store(str(tmp_path / "app.db"))
    store.migrate()
    user = store.create_user(
        username="jean",
        display_name="Jean",
        password_hash="x",
        session_secret="y",
        role="admin",
    )
    profile_id = store.profile_id_for_user(user["id"])
    assert store.list_devices(profile_id) == []
    created = store.create_device(
        profile_id,
        ble_address="02:00:00:00:00:01",
        label="Banheiro",
        enabled=False,
    )
    assert created["ble_address"] == "02:00:00:00:00:01"
    assert created["enabled"] is False
    assert created["protocol"] == "xiaomi_mibfs_v1"
    assert [d["id"] for d in store.list_devices(profile_id)] == [created["id"]]
    # Desabilitada não entra nas rotas do coletor.
    assert store.list_device_routes() == []
    store.update_device(created["id"], {"enabled": True})
    routes = store.list_device_routes()
    assert routes == [
        {
            "address": "02:00:00:00:00:01",
            "profile_id": profile_id,
            "device_id": created["id"],
            "protocol": "xiaomi_mibfs_v1",
            "service_uuid": "0000181b-0000-1000-8000-00805f9b34fb",
        }
    ]


def test_migrate_legacy_singleton_preserves_everything(tmp_path):
    from pathlib import Path

    db = str(tmp_path / "legacy.db")
    migrations = Path(__file__).resolve().parents[1] / "migrations"
    conn = connect(db)
    try:
        for name in ("0001_init.sql", "0002_auth.sql", "0003_settings.sql"):
            conn.executescript((migrations / name).read_text(encoding="utf-8"))
        conn.execute(
            "INSERT INTO auth (id, password_hash, session_secret, created_at, updated_at) "
            "VALUES (1, 'hashlegado', 'segredolegado', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')"
        )
        conn.execute(
            "INSERT INTO profile (id, height_cm, timezone, created_at, updated_at) "
            "VALUES (1, 175.0, 'UTC', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')"
        )
        conn.execute(
            "INSERT INTO device (id, ble_address, label, service_uuid, enabled, created_at, updated_at) "
            "VALUES (1, '02:00:00:00:00:01', 'Banheiro', '0000181b-0000-1000-8000-00805f9b34fb', 1, "
            "'2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')"
        )
        conn.execute(
            "INSERT INTO measurement (id, profile_id, device_id, session_id, measured_at_utc, "
            "local_day, timezone_at_capture, weight_kg, impedance_ohm, source, classification, "
            "raw_payload_hex, rssi_dbm, created_at, updated_at) VALUES ('m1', 1, 1, 'sess1', "
            "'2026-01-01T12:00:00Z', '2026-01-01', 'UTC', 80.0, 410, 'ble', 'official', 'aabb', -65, "
            "'2026-01-01T12:00:00Z', '2026-01-01T12:00:00Z')"
        )
        conn.execute(
            "INSERT INTO app_setting (key, value, updated_at) "
            "VALUES ('wu_experimental', '1', '2026-01-01T00:00:00Z')"
        )
    finally:
        conn.close()

    store = Store(db)
    store.migrate()

    admin = store.get_user_by_username("JEAN")  # case-insensitive
    assert admin is not None and admin["role"] == "admin"
    assert store._get_user_record(admin["id"])["password_hash"] == "hashlegado"
    profile = store.get_profile(admin["id"])
    assert profile["height_cm"] == 175.0
    devices = store.list_devices(profile["id"])
    assert len(devices) == 1
    assert devices[0]["ble_address"] == "02:00:00:00:00:01"
    rows = store.list_measurements(profile_id=profile["id"])
    assert len(rows) == 1
    assert rows[0]["device_id"] == devices[0]["id"]
    assert store.wu_experimental_enabled(admin["id"]) == (True, "saved")

    conn = connect(db)
    try:
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        conn.close()

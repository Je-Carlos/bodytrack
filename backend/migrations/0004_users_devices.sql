-- 0004: multiusuário e múltiplas balanças.
-- auth -> app_user (admin id=1), profile singleton -> profile por usuário,
-- device singleton -> device por perfil (com protocol), app_setting -> user_setting.
-- PRAGMA foreign_keys fica OFF durante o rebuild e volta no fim.

PRAGMA foreign_keys=OFF;

CREATE TABLE IF NOT EXISTS app_user (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    display_name TEXT,
    password_hash TEXT NOT NULL,
    session_secret TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('admin', 'user')),
    enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

INSERT INTO app_user (id, username, display_name, password_hash, session_secret, role, enabled, created_at, updated_at)
SELECT 1, 'jean', 'Jean', password_hash, session_secret, 'admin', 1, created_at, updated_at FROM auth;

INSERT INTO app_user (id, username, display_name, password_hash, session_secret, role, enabled, created_at, updated_at)
SELECT 1, 'jean', 'Jean', '!invalid-password-hash!', '!invalid-secret!', 'admin', 1, datetime('now'), datetime('now')
WHERE EXISTS (SELECT 1 FROM profile) AND NOT EXISTS (SELECT 1 FROM app_user);

CREATE TABLE profile_new (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL UNIQUE REFERENCES app_user(id) ON DELETE CASCADE,
    height_cm REAL,
    birth_date TEXT,
    sex_parameter TEXT CHECK (sex_parameter IN ('male', 'female')),
    timezone TEXT NOT NULL DEFAULT 'America/Sao_Paulo',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

INSERT INTO profile_new (id, user_id, height_cm, birth_date, sex_parameter, timezone, created_at, updated_at)
SELECT id, 1, height_cm, birth_date, sex_parameter, timezone, created_at, updated_at FROM profile;

CREATE TABLE device_new (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profile_new(id) ON DELETE CASCADE,
    ble_address TEXT NOT NULL UNIQUE,
    label TEXT,
    service_uuid TEXT NOT NULL,
    protocol TEXT NOT NULL DEFAULT 'xiaomi_mibfs_v1',
    enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

INSERT INTO device_new (id, profile_id, ble_address, label, service_uuid, protocol, enabled, created_at, updated_at)
SELECT id, 1, ble_address, label,
       COALESCE(service_uuid, '0000181b-0000-1000-8000-00805f9b34fb'),
       'xiaomi_mibfs_v1', enabled, created_at, updated_at
FROM device WHERE ble_address IS NOT NULL;

CREATE TABLE user_setting (
    user_id INTEGER NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (user_id, key)
);

INSERT INTO user_setting (user_id, key, value, updated_at)
SELECT 1, 'wu_experimental', value, updated_at FROM app_setting
WHERE key = 'wu_experimental' AND EXISTS (SELECT 1 FROM app_user WHERE id = 1);

CREATE TABLE system_setting (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

DROP TABLE device;
DROP TABLE profile;
ALTER TABLE profile_new RENAME TO profile;
ALTER TABLE device_new RENAME TO device;
DROP TABLE app_setting;
DROP TABLE auth;

PRAGMA foreign_keys=ON;

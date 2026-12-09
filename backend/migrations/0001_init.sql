-- 0001: esquema inicial (ADR-03). Um perfil e um dispositivo (singleton id=1).
-- IF NOT EXISTS em tudo: reaplicar após queda no meio é seguro.

CREATE TABLE IF NOT EXISTS profile (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    height_cm REAL,
    birth_date TEXT,
    sex_parameter TEXT CHECK (sex_parameter IN ('male', 'female')),
    timezone TEXT NOT NULL DEFAULT 'America/Sao_Paulo',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS device (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    ble_address TEXT,
    label TEXT,
    service_uuid TEXT,
    enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS measurement (
    id TEXT PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profile(id),
    device_id INTEGER REFERENCES device(id),
    session_id TEXT UNIQUE,
    measured_at_utc TEXT NOT NULL,
    local_day TEXT NOT NULL,
    timezone_at_capture TEXT NOT NULL,
    weight_kg REAL NOT NULL CHECK (weight_kg > 0),
    impedance_ohm INTEGER
        CHECK (impedance_ohm IS NULL OR (impedance_ohm > 0 AND impedance_ohm < 3000)),
    source TEXT NOT NULL CHECK (source IN ('ble', 'manual')),
    classification TEXT NOT NULL CHECK (classification IN ('official', 'extra')),
    raw_payload_hex TEXT,
    rssi_dbm INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- No máximo uma oficial por perfil/dia local.
CREATE UNIQUE INDEX IF NOT EXISTS idx_measurement_one_official_day
    ON measurement(profile_id, local_day) WHERE classification = 'official';
CREATE INDEX IF NOT EXISTS idx_measurement_day_class
    ON measurement(local_day, classification);
CREATE INDEX IF NOT EXISTS idx_measurement_measured
    ON measurement(measured_at_utc);

CREATE TABLE IF NOT EXISTS estimate (
    id INTEGER PRIMARY KEY,
    measurement_id TEXT NOT NULL REFERENCES measurement(id) ON DELETE CASCADE,
    metric_key TEXT NOT NULL,
    model_id TEXT NOT NULL,
    model_version TEXT NOT NULL,
    value REAL,
    unit TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ok', 'unavailable', 'experimental')),
    reason TEXT,
    inputs_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    UNIQUE (measurement_id, metric_key, model_id, model_version)
);

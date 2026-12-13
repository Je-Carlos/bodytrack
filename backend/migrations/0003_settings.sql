-- 0003: configurações do aplicativo (pares chave/valor); ex.: toggle do Wu.

CREATE TABLE IF NOT EXISTS app_setting (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

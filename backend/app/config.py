"""Configuração via variáveis de ambiente; defaults seguros para desenvolvimento.

Nenhum caminho padrão é tocado em disco na importação: `db_path` só será
usado a partir da Fase 3 (persistência), e os testes sempre usam tmp_path.
"""

import os
from dataclasses import dataclass
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parent.parent
_DEFAULT_DB_PATH = str(_BACKEND_DIR / "data" / "bodystate.db")
_DEFAULT_STATIC_DIR = str(_BACKEND_DIR.parent / "frontend" / "dist")

_TRUTHY = {"1", "true", "yes"}


def _env_bool(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in _TRUTHY


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return value if value > 0 else default


@dataclass(frozen=True)
class Settings:
    version: str = "0.1.0"
    test_mode: bool = False
    db_path: str = _DEFAULT_DB_PATH
    static_dir: str = _DEFAULT_STATIC_DIR
    timezone_default: str = "America/Sao_Paulo"
    log_level: str = "INFO"
    ble_device_address: str | None = None
    session_timeout_s: float = 60.0
    dedup_window_s: float = 10.0
    enable_wu_experimental: bool = False


def get_settings() -> Settings:
    """Lê o ambiente a cada chamada (testável com monkeypatch)."""
    address = (os.environ.get("BODYTRACK_BLE_ADDRESS") or "").strip()
    return Settings(
        test_mode=_env_bool("BODYTRACK_TEST_MODE"),
        db_path=os.environ.get("BODYTRACK_DB_PATH") or _DEFAULT_DB_PATH,
        static_dir=os.environ.get("BODYTRACK_STATIC_DIR") or _DEFAULT_STATIC_DIR,
        timezone_default=os.environ.get("BODYTRACK_TIMEZONE") or "America/Sao_Paulo",
        log_level=os.environ.get("BODYTRACK_LOG_LEVEL") or "INFO",
        ble_device_address=address or None,
        session_timeout_s=_env_float("BODYTRACK_SESSION_TIMEOUT_S", 60.0),
        dedup_window_s=_env_float("BODYTRACK_DEDUP_WINDOW_S", 10.0),
        enable_wu_experimental=_env_bool("BODYTRACK_ENABLE_WU_EXPERIMENTAL"),
    )

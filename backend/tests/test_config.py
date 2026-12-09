from pathlib import Path

import pytest

from app.config import Settings, get_settings


def test_defaults():
    s = Settings()
    assert s.version == "0.1.0"
    assert s.test_mode is False
    assert s.timezone_default == "America/Sao_Paulo"
    assert Path(s.db_path).parts[-2:] == ("data", "bodystate.db")
    assert Path(s.static_dir).parts[-2:] == ("frontend", "dist")


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("BODYTRACK_TEST_MODE", "1")
    monkeypatch.setenv("BODYTRACK_DB_PATH", "/tmp/custom.db")
    monkeypatch.setenv("BODYTRACK_STATIC_DIR", "/tmp/dist")
    monkeypatch.setenv("BODYTRACK_TIMEZONE", "UTC")
    monkeypatch.setenv("BODYTRACK_LOG_LEVEL", "DEBUG")
    s = get_settings()
    assert s.test_mode is True
    assert s.db_path == "/tmp/custom.db"
    assert s.static_dir == "/tmp/dist"
    assert s.timezone_default == "UTC"
    assert s.log_level == "DEBUG"


@pytest.mark.parametrize("raw", ["1", "true", "TRUE", "yes", " Yes "])
def test_mode_truthy(monkeypatch, raw):
    monkeypatch.setenv("BODYTRACK_TEST_MODE", raw)
    assert get_settings().test_mode is True


@pytest.mark.parametrize("raw", ["0", "false", "no", ""])
def test_mode_falsy(monkeypatch, raw):
    monkeypatch.setenv("BODYTRACK_TEST_MODE", raw)
    assert get_settings().test_mode is False


def test_mode_unset(monkeypatch):
    monkeypatch.delenv("BODYTRACK_TEST_MODE", raising=False)
    assert get_settings().test_mode is False


def test_ble_config_defaults():
    s = Settings()
    assert s.ble_device_address is None
    assert s.session_timeout_s == 60.0
    assert s.dedup_window_s == 10.0


def test_ble_config_env(monkeypatch):
    monkeypatch.setenv("BODYTRACK_BLE_ADDRESS", "02:00:00:00:00:01")
    monkeypatch.setenv("BODYTRACK_SESSION_TIMEOUT_S", "30")
    monkeypatch.setenv("BODYTRACK_DEDUP_WINDOW_S", "5.5")
    s = get_settings()
    assert s.ble_device_address == "02:00:00:00:00:01"
    assert s.session_timeout_s == 30.0
    assert s.dedup_window_s == 5.5


def test_ble_config_invalid_fallback(monkeypatch):
    monkeypatch.setenv("BODYTRACK_SESSION_TIMEOUT_S", "abc")
    monkeypatch.setenv("BODYTRACK_DEDUP_WINDOW_S", "-1")
    s = get_settings()
    assert s.session_timeout_s == 60.0
    assert s.dedup_window_s == 10.0

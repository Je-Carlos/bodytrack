import csv
import io
import os
import re
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Literal, TypeVar
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from .auth import (
    SESSION_MAX_AGE,
    hash_password,
    make_token,
    new_secret,
    peek_user_id,
    verify_password,
    verify_token,
)
from .collector import DeviceRoute
from .store import ConflictError, NotFoundError, Store

router = APIRouter()

T = TypeVar("T")


def _run(fn: Callable[[], T]) -> T:
    try:
        return fn()
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


def _store(request: Request) -> Store:
    store = getattr(request.app.state, "store", None)
    if store is None:
        raise HTTPException(status_code=503, detail="banco de dados não inicializado")
    return store


SESSION_COOKIE = "bodytrack_session"


def _is_secure(request: Request) -> bool:
    if os.environ.get("BODYTRACK_COOKIE_SECURE", "").strip().lower() in ("1", "true", "yes"):
        return True
    if request.headers.get("x-forwarded-proto") == "https":
        return True
    return request.url.scheme == "https"


def _public_user(record: dict) -> dict:
    return {
        "id": record["id"],
        "username": record["username"],
        "display_name": record["display_name"],
        "role": record["role"],
        "enabled": bool(record["enabled"]),
        "created_at": record["created_at"],
        "updated_at": record["updated_at"],
    }


def _current_user(request: Request) -> dict | None:
    """Usuário público da sessão válida, ou None (sem sessão/desabilitado)."""
    store = getattr(request.app.state, "store", None)
    if store is None:
        return None
    uid = peek_user_id(request.cookies.get(SESSION_COOKIE))
    if uid is None:
        return None
    record = store._get_user_record(uid)
    if record is None or not record["enabled"]:
        return None
    if verify_token(record["session_secret"], request.cookies.get(SESSION_COOKIE)) != uid:
        return None
    return _public_user(record)


def require_auth(request: Request) -> dict:
    user = _current_user(request)
    if user is None:
        raise HTTPException(status_code=401, detail="não autenticado")
    return user


def _require_admin(user: dict) -> None:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="requer administrador")


def _set_session_cookie(
    response: Response, request: Request, secret: str, user_id: int
) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        make_token(secret, user_id),
        max_age=SESSION_MAX_AGE,
        path="/",
        secure=_is_secure(request),
        httponly=True,
        samesite="lax",
    )


def _check_timezone(value: str | None) -> str | None:
    if value is None:
        return value
    try:
        ZoneInfo(value)
    except Exception as exc:
        raise ValueError(f"fuso horário inválido: {value}") from exc
    return value


# -- schemas ---------------------------------------------------------------


class CollectorStatus(BaseModel):
    state: str
    last_capture_at: datetime | None = None
    error: str | None = None


class StatusResponse(BaseModel):
    status: str
    version: str
    test_mode: bool
    collector: CollectorStatus
    server_time_utc: datetime


class ProfileIn(BaseModel):
    height_cm: float | None = Field(default=None, gt=0, le=300)
    birth_date: date | None = None
    sex_parameter: Literal["male", "female"] | None = None
    timezone: str | None = None

    @field_validator("timezone")
    @classmethod
    def _tz(cls, value: str | None) -> str | None:
        return _check_timezone(value)


class ProfileOut(BaseModel):
    id: int | None
    user_id: int | None = None
    height_cm: float | None
    birth_date: date | None
    sex_parameter: str | None
    timezone: str
    created_at: str | None
    updated_at: str | None


_MAC_RE = re.compile(r"^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")


class DeviceCreateIn(BaseModel):
    ble_address: str
    label: str | None = Field(default=None, max_length=100)
    service_uuid: str | None = None
    protocol: Literal["xiaomi_mibfs_v1"] = "xiaomi_mibfs_v1"
    enabled: bool = True
    profile_id: int | None = None

    @field_validator("ble_address")
    @classmethod
    def _mac(cls, value: str) -> str:
        if not _MAC_RE.match(value.strip()):
            raise ValueError("endereço BLE inválido (esperado AA:BB:CC:DD:EE:FF)")
        return value.strip().upper()


class DeviceUpdateIn(BaseModel):
    ble_address: str | None = None
    label: str | None = Field(default=None, max_length=100)
    service_uuid: str | None = None
    protocol: Literal["xiaomi_mibfs_v1"] | None = None
    enabled: bool | None = None
    profile_id: int | None = None

    @field_validator("ble_address")
    @classmethod
    def _mac(cls, value: str | None) -> str | None:
        if value is None:
            return value
        if not _MAC_RE.match(value.strip()):
            raise ValueError("endereço BLE inválido (esperado AA:BB:CC:DD:EE:FF)")
        return value.strip().upper()


class DeviceOut(BaseModel):
    id: int
    profile_id: int
    ble_address: str
    label: str | None
    service_uuid: str
    protocol: str
    enabled: bool
    created_at: str
    updated_at: str


class DiscoveryOut(BaseModel):
    active: bool
    expires_at: str | None
    candidates: list[dict]


class WuSettingOut(BaseModel):
    enabled: bool
    source: Literal["saved", "environment"]
    model: str = "WU_FOOT_TO_FOOT_2015"


class WuSettingIn(BaseModel):
    enabled: bool


class ManualIn(BaseModel):
    weight_kg: float = Field(gt=0, le=1000)
    impedance_ohm: int | None = Field(default=None, gt=0, lt=3000)
    measured_at: datetime | None = None
    timezone: str | None = None
    classification: Literal["official", "extra"] | None = None

    @field_validator("timezone")
    @classmethod
    def _tz(cls, value: str | None) -> str | None:
        return _check_timezone(value)


class PatchIn(BaseModel):
    classification: Literal["official", "extra"] | None = None
    weight_kg: float | None = Field(default=None, gt=0, le=1000)
    impedance_ohm: int | None = Field(default=None, gt=0, lt=3000)
    measured_at: datetime | None = None
    timezone: str | None = None

    @field_validator("timezone")
    @classmethod
    def _tz(cls, value: str | None) -> str | None:
        return _check_timezone(value)


class MeasurementOut(BaseModel):
    id: str
    device_id: int | None
    session_id: str | None
    measured_at: str
    local_day: str
    timezone_at_capture: str
    weight_kg: float
    impedance_ohm: int | None
    source: str
    classification: str
    created_at: str
    updated_at: str
    estimates: list[dict]


class MeasurementDetailOut(MeasurementOut):
    raw_payload_hex: str | None
    rssi_dbm: int | None


class UserOut(BaseModel):
    id: int
    username: str
    display_name: str | None
    role: str
    enabled: bool
    created_at: str
    updated_at: str


_USERNAME_RE = re.compile(r"^[a-z0-9_.-]{2,50}$")


def _check_username(value: str) -> str:
    normalized = value.strip().lower()
    if not _USERNAME_RE.match(normalized):
        raise ValueError("usuário inválido (use letras minúsculas, números, _ . -)")
    return normalized


class SetupIn(BaseModel):
    username: str = Field(min_length=2, max_length=50)
    display_name: str | None = Field(default=None, max_length=80)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("username")
    @classmethod
    def _user(cls, value: str) -> str:
        return _check_username(value)


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)


class UserCreateIn(BaseModel):
    username: str = Field(min_length=2, max_length=50)
    display_name: str | None = Field(default=None, max_length=80)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("username")
    @classmethod
    def _user(cls, value: str) -> str:
        return _check_username(value)


class UserUpdateIn(BaseModel):
    display_name: str | None = Field(default=None, max_length=80)
    enabled: bool | None = None


class PasswordResetIn(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)


class AuthStatusOut(BaseModel):
    initialized: bool
    authenticated: bool
    user: UserOut | None = None


class PasswordIn(BaseModel):
    password: str = Field(min_length=8, max_length=128)


class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


# -- autenticação --------------------------------------------------------------


def _auth_status(request: Request) -> AuthStatusOut:
    store = getattr(request.app.state, "store", None)
    initialized = store.count_users() > 0 if store is not None else False
    user = _current_user(request)
    return AuthStatusOut(
        initialized=initialized,
        authenticated=user is not None,
        user=UserOut(**user) if user is not None else None,
    )


@router.get("/auth/status", response_model=AuthStatusOut)
def get_auth_status(request: Request) -> AuthStatusOut:
    return _auth_status(request)


@router.post("/auth/setup", response_model=AuthStatusOut, status_code=201)
def setup_auth(payload: SetupIn, request: Request, response: Response) -> AuthStatusOut:
    store = _store(request)
    if store.count_users() > 0:
        raise HTTPException(status_code=409, detail="primeiro usuário já criado")
    secret = new_secret()
    user = _run(
        lambda: store.create_user(
            username=payload.username,
            display_name=payload.display_name,
            password_hash=hash_password(payload.password),
            session_secret=secret,
            role="admin",
        )
    )
    _set_session_cookie(response, request, secret, user["id"])
    return AuthStatusOut(initialized=True, authenticated=True, user=UserOut(**user))


@router.post("/auth/login", response_model=AuthStatusOut)
def login(payload: LoginIn, request: Request, response: Response) -> AuthStatusOut:
    store = _store(request)
    if store.count_users() == 0:
        raise HTTPException(status_code=409, detail="nenhum usuário criado")
    record = store.get_user_by_username(payload.username)
    if (
        record is None
        or not record["enabled"]
        or not verify_password(payload.password, record["password_hash"])
    ):
        raise HTTPException(status_code=401, detail="usuário ou senha inválidos")
    _set_session_cookie(response, request, record["session_secret"], record["id"])
    return AuthStatusOut(
        initialized=True, authenticated=True, user=UserOut(**_public_user(record))
    )


@router.post("/auth/logout", status_code=204)
def logout(request: Request) -> Response:
    resp = Response(status_code=204)
    resp.delete_cookie(
        SESSION_COOKIE, path="/", secure=_is_secure(request), httponly=True, samesite="lax"
    )
    return resp


@router.put("/auth/password", response_model=AuthStatusOut)
def change_password(
    payload: PasswordChangeIn,
    request: Request,
    response: Response,
    current_user: dict = Depends(require_auth),
) -> AuthStatusOut:
    store = _store(request)
    record = store._get_user_record(current_user["id"])
    assert record is not None
    if not verify_password(payload.current_password, record["password_hash"]):
        raise HTTPException(status_code=401, detail="senha atual inválida")
    secret = new_secret()  # rotaciona: invalida todas as sessões anteriores
    store.set_user_password(current_user["id"], hash_password(payload.new_password), secret)
    _set_session_cookie(response, request, secret, current_user["id"])
    return AuthStatusOut(initialized=True, authenticated=True, user=UserOut(**current_user))


# -- usuários (admin) ------------------------------------------------------------


@router.get("/users", response_model=list[UserOut])
def list_users(
    request: Request, current_user: dict = Depends(require_auth)
) -> list[dict]:
    _require_admin(current_user)
    return _run(lambda: _store(request).list_users())


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(
    payload: UserCreateIn,
    request: Request,
    current_user: dict = Depends(require_auth),
) -> dict:
    _require_admin(current_user)
    return _run(
        lambda: _store(request).create_user(
            username=payload.username,
            display_name=payload.display_name,
            password_hash=hash_password(payload.password),
            session_secret=new_secret(),
            role="user",
        )
    )


@router.put("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserUpdateIn,
    request: Request,
    current_user: dict = Depends(require_auth),
) -> dict:
    _require_admin(current_user)
    store = _store(request)
    record = _run(lambda: store._get_user_record_or_404(user_id))
    if payload.enabled is False:
        if user_id == current_user["id"]:
            raise HTTPException(status_code=409, detail="você não pode desativar a si mesmo")
        if record["role"] == "admin" and store.count_enabled_admins() <= 1:
            raise HTTPException(status_code=409, detail="não é possível desativar o último administrador")
    return _run(
        lambda: store.update_user(
            user_id, display_name=payload.display_name, enabled=payload.enabled
        )
    )


@router.put("/users/{user_id}/password", response_model=UserOut)
def reset_user_password(
    user_id: int,
    payload: PasswordResetIn,
    request: Request,
    current_user: dict = Depends(require_auth),
) -> dict:
    _require_admin(current_user)
    store = _store(request)
    _run(lambda: store._get_user_record_or_404(user_id))
    _run(
        lambda: store.set_user_password(
            user_id, hash_password(payload.new_password), new_secret()
        )
    )
    record = store._get_user_record(user_id)
    assert record is not None
    return _public_user(record)


# -- status ------------------------------------------------------------------


@router.get("/status", response_model=StatusResponse)
def get_status(request: Request) -> StatusResponse:
    settings = request.app.state.settings
    collector = getattr(request.app.state, "collector", None)
    snap = collector.snapshot() if collector is not None else None
    return StatusResponse(
        status="ok",
        version=settings.version,
        test_mode=settings.test_mode,
        collector=(
            CollectorStatus(
                state=snap.state,
                last_capture_at=snap.last_capture_at,
                error=snap.error,
            )
            if snap is not None
            else CollectorStatus(state="not_configured")
        ),
        server_time_utc=datetime.now(timezone.utc),
    )


# -- perfil e dispositivo ----------------------------------------------------


@router.get("/profile", response_model=ProfileOut)
def get_profile(
    request: Request, current_user: dict = Depends(require_auth)
) -> dict:
    return _run(lambda: _store(request).get_profile(current_user["id"]))


@router.put("/profile", response_model=ProfileOut)
def put_profile(
    payload: ProfileIn,
    request: Request,
    current_user: dict = Depends(require_auth),
) -> dict:
    return _run(
        lambda: _store(request).upsert_profile(
            payload.model_dump(), user_id=current_user["id"]
        )
    )


def _sync_collector_devices(request: Request, store: Store) -> None:
    collector = getattr(request.app.state, "collector", None)
    if collector is not None and hasattr(collector, "set_devices"):
        collector.set_devices(
            [DeviceRoute(**r) for r in store.list_device_routes()]
        )


def _own_profile_id(store: Store, current_user: dict, *, create: bool = False) -> int | None:
    return store.profile_id_for_user(current_user["id"], create=create)


@router.get("/devices", response_model=list[DeviceOut])
def list_devices(
    request: Request, current_user: dict = Depends(require_auth)
) -> list[dict]:
    store = _store(request)
    if current_user["role"] == "admin":
        return _run(lambda: store.list_devices())
    own = _own_profile_id(store, current_user)
    if own is None:
        return []
    return _run(lambda: store.list_devices(own))


@router.post("/devices/discovery", response_model=DiscoveryOut)
async def start_discovery(
    request: Request, current_user: dict = Depends(require_auth)
) -> dict:
    collector = getattr(request.app.state, "collector", None)
    if collector is None:
        raise HTTPException(status_code=503, detail="coletor não inicializado")
    if not getattr(collector, "is_enabled", True):
        raise HTTPException(status_code=409, detail="coletor desligado (modo teste)")
    await collector.start_discovery(60.0)
    return collector.discovery_snapshot()


@router.get("/devices/discovery", response_model=DiscoveryOut)
def get_discovery(
    request: Request, current_user: dict = Depends(require_auth)
) -> dict:
    collector = getattr(request.app.state, "collector", None)
    if collector is None or not hasattr(collector, "discovery_snapshot"):
        return {"active": False, "expires_at": None, "candidates": []}
    return collector.discovery_snapshot()


@router.post("/devices", response_model=DeviceOut, status_code=201)
def create_device(
    payload: DeviceCreateIn,
    request: Request,
    current_user: dict = Depends(require_auth),
) -> dict:
    store = _store(request)
    own_pid = _own_profile_id(store, current_user, create=True)
    target_pid = payload.profile_id or own_pid
    if target_pid != own_pid:
        _require_admin(current_user)
        if store.get_profile_by_id(target_pid) is None:
            raise HTTPException(status_code=404, detail="perfil não encontrado")
    device = _run(
        lambda: store.create_device(
            target_pid,
            ble_address=payload.ble_address,
            label=payload.label,
            service_uuid=payload.service_uuid,
            protocol=payload.protocol,
            enabled=payload.enabled,
        )
    )
    _sync_collector_devices(request, store)
    return device


@router.put("/devices/{device_id}", response_model=DeviceOut)
def update_device(
    device_id: int,
    payload: DeviceUpdateIn,
    request: Request,
    current_user: dict = Depends(require_auth),
) -> dict:
    store = _store(request)
    device = _run(lambda: store.get_device_record(device_id))
    own_pid = _own_profile_id(store, current_user)
    if current_user["role"] != "admin" and device["profile_id"] != own_pid:
        raise HTTPException(status_code=404, detail="balança não encontrada")
    patch = {
        field: getattr(payload, field)
        for field in payload.model_fields_set
    }
    if "profile_id" in patch and patch["profile_id"] != device["profile_id"]:
        _require_admin(current_user)
        if store.get_profile_by_id(patch["profile_id"]) is None:
            raise HTTPException(status_code=404, detail="perfil não encontrado")
    updated = _run(lambda: store.update_device(device_id, patch))
    _sync_collector_devices(request, store)
    return updated


@router.delete("/devices/{device_id}", status_code=204)
def delete_device(
    device_id: int,
    request: Request,
    current_user: dict = Depends(require_auth),
) -> Response:
    store = _store(request)
    device = _run(lambda: store.get_device_record(device_id))
    own_pid = _own_profile_id(store, current_user)
    if current_user["role"] != "admin" and device["profile_id"] != own_pid:
        raise HTTPException(status_code=404, detail="balança não encontrada")
    _run(lambda: store.delete_device(device_id))
    _sync_collector_devices(request, store)
    return Response(status_code=204)


@router.get("/settings/wu", response_model=WuSettingOut)
def get_wu_setting(
    request: Request, current_user: dict = Depends(require_auth)
) -> WuSettingOut:
    enabled, source = _store(request).wu_experimental_enabled(current_user["id"])
    return WuSettingOut(enabled=enabled, source=source)  # type: ignore[arg-type]


@router.put("/settings/wu", response_model=WuSettingOut)
def put_wu_setting(
    payload: WuSettingIn,
    request: Request,
    current_user: dict = Depends(require_auth),
) -> WuSettingOut:
    _store(request).set_wu_experimental(payload.enabled, current_user["id"])
    return WuSettingOut(enabled=payload.enabled, source="saved")


# -- medições ------------------------------------------------------------------


def _resolve_tz(
    request: Request, store: Store, current_user: dict, tz: str | None
) -> str:
    if tz:
        return tz
    profile = _run(lambda: store.get_profile(current_user["id"]))
    return profile["timezone"] or request.app.state.settings.timezone_default


def _aware(dt: datetime | None, tz_name: str) -> datetime:
    if dt is None:
        return datetime.now(timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=ZoneInfo(tz_name))
    return dt


@router.post("/measurements", response_model=MeasurementOut, status_code=201)
def create_measurement(
    payload: ManualIn,
    request: Request,
    current_user: dict = Depends(require_auth),
) -> dict:
    store = _store(request)
    tz_name = _resolve_tz(request, store, current_user, payload.timezone)
    profile_id = store.ensure_profile(current_user["id"])
    return _run(
        lambda: store.create_manual(
            profile_id=profile_id,
            weight_kg=payload.weight_kg,
            impedance_ohm=payload.impedance_ohm,
            measured_at=_aware(payload.measured_at, tz_name),
            timezone_name=tz_name,
            classification=payload.classification,
        )
    )


@router.get("/measurements", response_model=list[MeasurementOut])
def list_measurements(
    request: Request,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    from_day: date | None = Query(default=None, alias="from"),
    to_day: date | None = Query(default=None, alias="to"),
    classification: Literal["official", "extra"] | None = None,
    source: Literal["ble", "manual"] | None = None,
    current_user: dict = Depends(require_auth),
) -> list[dict]:
    store = _store(request)
    pid = _own_profile_id(store, current_user)
    if pid is None:
        return []
    return _run(
        lambda: store.list_measurements(
            profile_id=pid,
            limit=limit,
            offset=offset,
            day_from=from_day.isoformat() if from_day else None,
            day_to=to_day.isoformat() if to_day else None,
            classification=classification,
            source=source,
        )
    )


@router.get("/measurements/{measurement_id}", response_model=MeasurementDetailOut)
def get_measurement(
    measurement_id: str,
    request: Request,
    current_user: dict = Depends(require_auth),
) -> dict:
    store = _store(request)
    pid = _own_profile_id(store, current_user) or -1
    return _run(
        lambda: store.get_measurement(measurement_id, profile_id=pid, detail=True)
    )


@router.patch("/measurements/{measurement_id}", response_model=MeasurementOut)
def patch_measurement(
    measurement_id: str,
    payload: PatchIn,
    request: Request,
    current_user: dict = Depends(require_auth),
) -> dict:
    store = _store(request)
    pid = _own_profile_id(store, current_user) or -1
    fields = payload.model_fields_set
    patch: dict = {}
    if "classification" in fields:
        patch["classification"] = payload.classification
    if "weight_kg" in fields:
        patch["weight_kg"] = payload.weight_kg
    if "impedance_ohm" in fields:
        patch["impedance_ohm"] = payload.impedance_ohm
    if "timezone" in fields and payload.timezone:
        patch["timezone_name"] = payload.timezone
    if "measured_at" in fields and payload.measured_at is not None:
        tz_name = patch.get("timezone_name")
        if tz_name is None:
            current = _run(
                lambda: store.get_measurement(measurement_id, profile_id=pid)
            )
            tz_name = current["timezone_at_capture"]
        patch["measured_at"] = _aware(payload.measured_at, tz_name)
    return _run(lambda: store.update_measurement(measurement_id, patch, pid))


@router.delete("/measurements/{measurement_id}", status_code=204)
def delete_measurement(
    measurement_id: str,
    request: Request,
    current_user: dict = Depends(require_auth),
) -> Response:
    store = _store(request)
    pid = _own_profile_id(store, current_user) or -1
    _run(lambda: store.delete_measurement(measurement_id, pid))
    return Response(status_code=204)


# -- dashboard e trends --------------------------------------------------------


class DashboardOut(BaseModel):
    latest_official: MeasurementOut | None
    previous_official: MeasurementOut | None
    weight_change_kg: float | None
    trailing_7d_average_kg: float | None
    trailing_7d_days: int
    collector: CollectorStatus


class TrendDayOut(BaseModel):
    local_day: str
    weight_kg: float
    impedance_ohm: int | None
    trailing_7d_average_kg: float | None
    trailing_7d_days: int


class TrendsOut(BaseModel):
    from_: str = Field(alias="from")
    to: str
    days: list[TrendDayOut]


def _collector_out(request: Request) -> CollectorStatus:
    collector = getattr(request.app.state, "collector", None)
    snap = collector.snapshot() if collector is not None else None
    if snap is None:
        return CollectorStatus(state="not_configured")
    return CollectorStatus(
        state=snap.state, last_capture_at=snap.last_capture_at, error=snap.error
    )


@router.get("/dashboard", response_model=DashboardOut)
def get_dashboard(
    request: Request, current_user: dict = Depends(require_auth)
) -> dict:
    store = _store(request)
    pid = _own_profile_id(store, current_user) or -1
    data = _run(lambda: store.dashboard(pid))
    data["collector"] = _collector_out(request)
    return data


@router.get("/trends", response_model=TrendsOut)
def get_trends(
    request: Request,
    from_day: date | None = Query(default=None, alias="from"),
    to_day: date | None = Query(default=None, alias="to"),
    current_user: dict = Depends(require_auth),
) -> dict:
    store = _store(request)
    pid = _own_profile_id(store, current_user) or -1
    if to_day is None:
        tz_name = _run(lambda: store.get_profile(current_user["id"]))["timezone"] or (
            request.app.state.settings.timezone_default
        )
        to_day = datetime.now(ZoneInfo(tz_name)).date()
    if from_day is None:
        from_day = to_day - timedelta(days=29)
    if from_day > to_day:
        raise HTTPException(status_code=422, detail="'from' maior que 'to'")
    return _run(lambda: store.trends(from_day, to_day, pid))


@router.get("/export")
def export_data(
    request: Request,
    format: Literal["csv", "json"] = "json",
    current_user: dict = Depends(require_auth),
):
    store = _store(request)
    pid = _own_profile_id(store, current_user) or -1
    rows = _run(lambda: store.export_measurements(pid))
    if format == "json":
        return JSONResponse(
            content={
                "exported_at": datetime.now(timezone.utc)
                .isoformat()
                .replace("+00:00", "Z"),
                "measurements": rows,
            },
            headers={
                "Content-Disposition": 'attachment; filename="bodytrack-export.json"'
            },
        )
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        [
            "id",
            "measured_at",
            "local_day",
            "timezone",
            "weight_kg",
            "impedance_ohm",
            "source",
            "classification",
            "session_id",
            "bmi",
            "ree",
        ]
    )
    for r in rows:
        est = {e["metric_key"]: e["value"] for e in r["estimates"]}
        writer.writerow(
            [
                r["id"],
                r["measured_at"],
                r["local_day"],
                r["timezone_at_capture"],
                r["weight_kg"],
                r["impedance_ohm"] if r["impedance_ohm"] is not None else "",
                r["source"],
                r["classification"],
                r["session_id"] or "",
                est.get("bmi") if est.get("bmi") is not None else "",
                est.get("ree") if est.get("ree") is not None else "",
            ]
        )
    return Response(
        content=out.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="bodytrack-export.csv"'},
    )


@router.get("/backup")
def download_backup(
    request: Request, current_user: dict = Depends(require_auth)
) -> Response:
    _require_admin(current_user)
    store = _store(request)
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
    tmp.close()
    try:
        store.backup_to(tmp.name)
        data = Path(tmp.name).read_bytes()
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    filename = datetime.now(timezone.utc).strftime("bodytrack-backup-%Y%m%d-%H%M%S.db")
    return Response(
        content=data,
        media_type="application/vnd.sqlite3",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

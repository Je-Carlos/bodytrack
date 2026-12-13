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
    verify_password,
    verify_token,
)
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


def _session_token(request: Request) -> str | None:
    store = getattr(request.app.state, "store", None)
    if store is None:
        return None
    row = store.get_auth()
    if row is None:
        return None
    if verify_token(row["session_secret"], request.cookies.get(SESSION_COOKIE)):
        return row["session_secret"]
    return None


def require_auth(request: Request) -> None:
    if _session_token(request) is None:
        raise HTTPException(status_code=401, detail="não autenticado")


def _set_session_cookie(response: Response, request: Request, secret: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        make_token(secret),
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
    height_cm: float | None
    birth_date: date | None
    sex_parameter: str | None
    timezone: str
    created_at: str | None
    updated_at: str | None


_MAC_RE = re.compile(r"^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")


class DeviceIn(BaseModel):
    ble_address: str | None = None
    label: str | None = Field(default=None, max_length=100)
    service_uuid: str | None = None
    enabled: bool = True

    @field_validator("ble_address")
    @classmethod
    def _mac(cls, value: str | None) -> str | None:
        if value is None:
            return value
        if not _MAC_RE.match(value):
            raise ValueError("endereço BLE inválido (esperado AA:BB:CC:DD:EE:FF)")
        return value.upper()


class DeviceOut(BaseModel):
    id: int | None
    ble_address: str | None
    label: str | None
    service_uuid: str
    enabled: bool
    created_at: str | None
    updated_at: str | None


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


class AuthStatusOut(BaseModel):
    initialized: bool
    authenticated: bool


class PasswordIn(BaseModel):
    password: str = Field(min_length=8, max_length=128)


class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


# -- autenticação --------------------------------------------------------------


def _auth_status(request: Request) -> AuthStatusOut:
    store = getattr(request.app.state, "store", None)
    row = store.get_auth() if store is not None else None
    return AuthStatusOut(
        initialized=row is not None,
        authenticated=_session_token(request) is not None,
    )


@router.get("/auth/status", response_model=AuthStatusOut)
def get_auth_status(request: Request) -> AuthStatusOut:
    return _auth_status(request)


@router.post("/auth/setup", response_model=AuthStatusOut, status_code=201)
def setup_auth(payload: PasswordIn, request: Request, response: Response) -> AuthStatusOut:
    store = _store(request)
    if store.get_auth() is not None:
        raise HTTPException(status_code=409, detail="senha já definida")
    secret = new_secret()
    store.create_auth(hash_password(payload.password), secret)
    _set_session_cookie(response, request, secret)
    return AuthStatusOut(initialized=True, authenticated=True)


@router.post("/auth/login", response_model=AuthStatusOut)
def login(payload: PasswordIn, request: Request, response: Response) -> AuthStatusOut:
    store = _store(request)
    row = store.get_auth()
    if row is None:
        raise HTTPException(status_code=409, detail="nenhuma senha definida")
    if not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="senha inválida")
    _set_session_cookie(response, request, row["session_secret"])
    return AuthStatusOut(initialized=True, authenticated=True)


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
    _auth: None = Depends(require_auth),
) -> AuthStatusOut:
    store = _store(request)
    row = store.get_auth()
    assert row is not None  # require_auth garantiu sessão válida
    if not verify_password(payload.current_password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="senha atual inválida")
    secret = new_secret()  # rotaciona: invalida todas as sessões anteriores
    store.update_auth_password(hash_password(payload.new_password), secret)
    _set_session_cookie(response, request, secret)
    return AuthStatusOut(initialized=True, authenticated=True)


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
def get_profile(request: Request, _auth: None = Depends(require_auth)) -> dict:
    return _run(lambda: _store(request).get_profile())


@router.put("/profile", response_model=ProfileOut)
def put_profile(
    payload: ProfileIn, request: Request, _auth: None = Depends(require_auth)
) -> dict:
    return _run(lambda: _store(request).upsert_profile(payload.model_dump()))


@router.get("/device", response_model=DeviceOut)
def get_device(request: Request, _auth: None = Depends(require_auth)) -> dict:
    return _run(lambda: _store(request).get_device())


@router.put("/device", response_model=DeviceOut)
def put_device(
    payload: DeviceIn, request: Request, _auth: None = Depends(require_auth)
) -> dict:
    return _run(lambda: _store(request).upsert_device(payload.model_dump()))


@router.get("/settings/wu", response_model=WuSettingOut)
def get_wu_setting(
    request: Request, _auth: None = Depends(require_auth)
) -> WuSettingOut:
    enabled, source = _store(request).wu_experimental_enabled()
    return WuSettingOut(enabled=enabled, source=source)  # type: ignore[arg-type]


@router.put("/settings/wu", response_model=WuSettingOut)
def put_wu_setting(
    payload: WuSettingIn, request: Request, _auth: None = Depends(require_auth)
) -> WuSettingOut:
    _store(request).set_wu_experimental(payload.enabled)
    return WuSettingOut(enabled=payload.enabled, source="saved")


# -- medições ------------------------------------------------------------------


def _resolve_tz(request: Request, store: Store, tz: str | None) -> str:
    if tz:
        return tz
    profile = _run(store.get_profile)
    return profile["timezone"] or request.app.state.settings.timezone_default


def _aware(dt: datetime | None, tz_name: str) -> datetime:
    if dt is None:
        return datetime.now(timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=ZoneInfo(tz_name))
    return dt


@router.post("/measurements", response_model=MeasurementOut, status_code=201)
def create_measurement(
    payload: ManualIn, request: Request, _auth: None = Depends(require_auth)
) -> dict:
    store = _store(request)
    tz_name = _resolve_tz(request, store, payload.timezone)
    return _run(
        lambda: store.create_manual(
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
    _auth: None = Depends(require_auth),
) -> list[dict]:
    return _run(
        lambda: _store(request).list_measurements(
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
    measurement_id: str, request: Request, _auth: None = Depends(require_auth)
) -> dict:
    return _run(lambda: _store(request).get_measurement(measurement_id, detail=True))


@router.patch("/measurements/{measurement_id}", response_model=MeasurementOut)
def patch_measurement(
    measurement_id: str,
    payload: PatchIn,
    request: Request,
    _auth: None = Depends(require_auth),
) -> dict:
    store = _store(request)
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
            current = _run(lambda: store.get_measurement(measurement_id))
            tz_name = current["timezone_at_capture"]
        patch["measured_at"] = _aware(payload.measured_at, tz_name)
    return _run(lambda: store.update_measurement(measurement_id, patch))


@router.delete("/measurements/{measurement_id}", status_code=204)
def delete_measurement(
    measurement_id: str, request: Request, _auth: None = Depends(require_auth)
) -> Response:
    _run(lambda: _store(request).delete_measurement(measurement_id))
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
def get_dashboard(request: Request, _auth: None = Depends(require_auth)) -> dict:
    data = _run(lambda: _store(request).dashboard())
    data["collector"] = _collector_out(request)
    return data


@router.get("/trends", response_model=TrendsOut)
def get_trends(
    request: Request,
    from_day: date | None = Query(default=None, alias="from"),
    to_day: date | None = Query(default=None, alias="to"),
    _auth: None = Depends(require_auth),
) -> dict:
    store = _store(request)
    if to_day is None:
        tz_name = _run(store.get_profile)["timezone"] or (
            request.app.state.settings.timezone_default
        )
        to_day = datetime.now(ZoneInfo(tz_name)).date()
    if from_day is None:
        from_day = to_day - timedelta(days=29)
    if from_day > to_day:
        raise HTTPException(status_code=422, detail="'from' maior que 'to'")
    return _run(lambda: store.trends(from_day, to_day))


@router.get("/export")
def export_data(
    request: Request,
    format: Literal["csv", "json"] = "json",
    _auth: None = Depends(require_auth),
):
    rows = _run(lambda: _store(request).export_measurements())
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
    request: Request, _auth: None = Depends(require_auth)
) -> Response:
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

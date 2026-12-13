"""Repositório SQLite: usuários, perfis, dispositivos e medições.

Conexão curta por operação e transações `BEGIN IMMEDIATE` nas escritas que
decidem a classificação oficial/extra. Leituras/escritas de medições e do
perfil são sempre escopadas pelo usuário (isolamento entre contas).
"""

from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
import json
from typing import Iterator
from uuid import uuid4
from zoneinfo import ZoneInfo
import sqlite3

from .ble import SCALE_SERVICE_UUID, CompletedSession
from .calculations import age_at, compute_estimates
from .db import connect, migrate


class NotFoundError(Exception):
    pass


class ConflictError(Exception):
    pass


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _iso_z(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _local_day(measured_at: datetime, timezone_name: str) -> str:
    if measured_at.tzinfo is None:
        measured_at = measured_at.replace(tzinfo=timezone.utc)
    return measured_at.astimezone(ZoneInfo(timezone_name)).date().isoformat()


class Store:
    def __init__(
        self,
        db_path: str,
        default_timezone: str = "America/Sao_Paulo",
        enable_wu_experimental: bool = False,
    ):
        self.db_path = db_path
        self.default_timezone = default_timezone
        self.enable_wu_experimental = enable_wu_experimental
        self._wu_saved_cache: dict[int, bool] = {}

    def migrate(self) -> None:
        migrate(self.db_path)

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        conn = connect(self.db_path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        finally:
            conn.close()

    @contextmanager
    def _read(self) -> Iterator[sqlite3.Connection]:
        conn = connect(self.db_path)
        try:
            yield conn
        finally:
            conn.close()

    # -- usuários e seus perfis ----------------------------------------------
    @staticmethod
    def _serialize_user(row: sqlite3.Row) -> dict:
        return {
            "id": row["id"],
            "username": row["username"],
            "display_name": row["display_name"],
            "role": row["role"],
            "enabled": bool(row["enabled"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _ensure_profile(self, conn: sqlite3.Connection, user_id: int) -> int:
        row = conn.execute(
            "SELECT id FROM profile WHERE user_id = ?", (user_id,)
        ).fetchone()
        if row is not None:
            return row["id"]
        now = _now_iso()
        cursor = conn.execute(
            "INSERT INTO profile (user_id, timezone, created_at, updated_at) "
            "VALUES (?, ?, ?, ?)",
            (user_id, self.default_timezone, now, now),
        )
        return int(cursor.lastrowid)

    def ensure_profile(self, user_id: int) -> int:
        with self._tx() as conn:
            return self._ensure_profile(conn, user_id)

    def profile_id_for_user(self, user_id: int, *, create: bool = False) -> int | None:
        if create:
            return self.ensure_profile(user_id)
        with self._read() as conn:
            row = conn.execute(
                "SELECT id FROM profile WHERE user_id = ?", (user_id,)
            ).fetchone()
        return int(row["id"]) if row is not None else None

    def create_user(
        self,
        *,
        username: str,
        display_name: str | None,
        password_hash: str,
        session_secret: str,
        role: str = "user",
    ) -> dict:
        now = _now_iso()
        try:
            with self._tx() as conn:
                cursor = conn.execute(
                    "INSERT INTO app_user (username, display_name, password_hash, "
                    "session_secret, role, enabled, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, 1, ?, ?)",
                    (username, display_name, password_hash, session_secret, role, now, now),
                )
                user_id = int(cursor.lastrowid)
                self._ensure_profile(conn, user_id)
        except sqlite3.IntegrityError as exc:
            raise ConflictError("nome de usuário já existe") from exc
        record = self._get_user_record(user_id)
        assert record is not None
        return self._serialize_user(record)

    def _get_user_record(self, user_id: int) -> dict | None:
        with self._read() as conn:
            row = conn.execute(
                "SELECT * FROM app_user WHERE id = ?", (user_id,)
            ).fetchone()
        return dict(row) if row is not None else None

    def get_user(self, user_id: int) -> dict | None:
        record = self._get_user_record(user_id)
        if record is None:
            return None

        class _Row(dict):
            pass

        return self._serialize_user(_Row(record))  # type: ignore[arg-type]

    def get_user_by_username(self, username: str) -> dict | None:
        with self._read() as conn:
            row = conn.execute(
                "SELECT * FROM app_user WHERE username = ? COLLATE NOCASE",
                (username,),
            ).fetchone()
        return dict(row) if row is not None else None

    def list_users(self) -> list[dict]:
        with self._read() as conn:
            rows = conn.execute(
                "SELECT * FROM app_user ORDER BY created_at, id"
            ).fetchall()
        return [self._serialize_user(r) for r in rows]

    def count_users(self) -> int:
        with self._read() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM app_user").fetchone()[0])

    def count_enabled_admins(self) -> int:
        with self._read() as conn:
            return int(
                conn.execute(
                    "SELECT COUNT(*) FROM app_user WHERE role = 'admin' AND enabled = 1"
                ).fetchone()[0]
            )

    def _get_user_record_or_404(self, user_id: int) -> dict:
        record = self._get_user_record(user_id)
        if record is None:
            raise NotFoundError("usuário não encontrado")
        return record

    def set_user_password(
        self, user_id: int, password_hash: str, session_secret: str
    ) -> None:
        with self._tx() as conn:
            conn.execute(
                "UPDATE app_user SET password_hash = ?, session_secret = ?, "
                "updated_at = ? WHERE id = ?",
                (password_hash, session_secret, _now_iso(), user_id),
            )

    def update_user(
        self, user_id: int, *, display_name: str | None = None, enabled: bool | None = None
    ) -> dict:
        with self._tx() as conn:
            row = conn.execute(
                "SELECT display_name, enabled FROM app_user WHERE id = ?", (user_id,)
            ).fetchone()
            if row is None:
                raise NotFoundError("usuário não encontrado")
            conn.execute(
                "UPDATE app_user SET display_name = ?, enabled = ?, updated_at = ? "
                "WHERE id = ?",
                (
                    row["display_name"] if display_name is None else display_name,
                    row["enabled"] if enabled is None else (1 if enabled else 0),
                    _now_iso(),
                    user_id,
                ),
            )
        record = self._get_user_record(user_id)
        assert record is not None

        class _Row(dict):
            pass

        return self._serialize_user(_Row(record))  # type: ignore[arg-type]

    def get_profile_by_id(self, profile_id: int) -> dict | None:
        with self._read() as conn:
            row = conn.execute(
                "SELECT * FROM profile WHERE id = ?", (profile_id,)
            ).fetchone()
        return dict(row) if row is not None else None

    def get_profile(self, user_id: int = 1) -> dict:
        with self._read() as conn:
            row = conn.execute(
                "SELECT * FROM profile WHERE user_id = ?", (user_id,)
            ).fetchone()
        if row is None:
            return {
                "id": None,
                "user_id": user_id,
                "height_cm": None,
                "birth_date": None,
                "sex_parameter": None,
                "timezone": self.default_timezone,
                "created_at": None,
                "updated_at": None,
            }
        return dict(row)

    def upsert_profile(self, data: dict, user_id: int = 1) -> dict:
        birth_date = data.get("birth_date")
        with self._tx() as conn:
            profile_id = self._ensure_profile(conn, user_id)
            conn.execute(
                "UPDATE profile SET height_cm = ?, birth_date = ?, sex_parameter = ?, "
                "timezone = ?, updated_at = ? WHERE id = ?",
                (
                    data.get("height_cm"),
                    str(birth_date) if birth_date is not None else None,
                    data.get("sex_parameter"),
                    data.get("timezone") or self.default_timezone,
                    _now_iso(),
                    profile_id,
                ),
            )
        return self.get_profile(user_id)

    # -- dispositivos (balanças por perfil) -----------------------------------
    @staticmethod
    def _serialize_device(row: sqlite3.Row) -> dict:
        result = dict(row)
        result["enabled"] = bool(result["enabled"])
        return result

    def list_devices(self, profile_id: int | None = None) -> list[dict]:
        with self._read() as conn:
            if profile_id is None:
                rows = conn.execute(
                    "SELECT * FROM device ORDER BY created_at, id"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM device WHERE profile_id = ? ORDER BY created_at, id",
                    (profile_id,),
                ).fetchall()
        return [self._serialize_device(r) for r in rows]

    def get_device_record(self, device_id: int) -> dict:
        with self._read() as conn:
            row = conn.execute(
                "SELECT * FROM device WHERE id = ?", (device_id,)
            ).fetchone()
        if row is None:
            raise NotFoundError("balança não encontrada")
        return self._serialize_device(row)

    def create_device(
        self,
        profile_id: int,
        *,
        ble_address: str,
        label: str | None = None,
        service_uuid: str | None = None,
        protocol: str = "xiaomi_mibfs_v1",
        enabled: bool = True,
    ) -> dict:
        now = _now_iso()
        try:
            with self._tx() as conn:
                cursor = conn.execute(
                    "INSERT INTO device (profile_id, ble_address, label, service_uuid, "
                    "protocol, enabled, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        profile_id,
                        ble_address.strip().upper(),
                        label,
                        (service_uuid or SCALE_SERVICE_UUID).lower(),
                        protocol,
                        1 if enabled else 0,
                        now,
                        now,
                    ),
                )
                device_id = int(cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise ConflictError("endereço já cadastrado para esta ou outra conta") from exc
        return self.get_device_record(device_id)

    def update_device(self, device_id: int, patch: dict) -> dict:
        with self._tx() as conn:
            row = conn.execute(
                "SELECT * FROM device WHERE id = ?", (device_id,)
            ).fetchone()
            if row is None:
                raise NotFoundError("balança não encontrada")
            values = {
                "profile_id": patch.get("profile_id", row["profile_id"]),
                "ble_address": (
                    patch["ble_address"].strip().upper()
                    if patch.get("ble_address")
                    else row["ble_address"]
                ),
                "label": patch.get("label", row["label"]),
                "service_uuid": (
                    patch["service_uuid"].lower()
                    if patch.get("service_uuid")
                    else row["service_uuid"]
                ),
                "protocol": patch.get("protocol", row["protocol"]),
                "enabled": (
                    (1 if patch["enabled"] else 0)
                    if "enabled" in patch
                    else row["enabled"]
                ),
            }
            try:
                conn.execute(
                    "UPDATE device SET profile_id = ?, ble_address = ?, label = ?, "
                    "service_uuid = ?, protocol = ?, enabled = ?, updated_at = ? "
                    "WHERE id = ?",
                    (*values.values(), _now_iso(), device_id),
                )
            except sqlite3.IntegrityError as exc:
                raise ConflictError("endereço já cadastrado para esta ou outra conta") from exc
        return self.get_device_record(device_id)

    def delete_device(self, device_id: int) -> None:
        with self._tx() as conn:
            row = conn.execute(
                "SELECT id FROM device WHERE id = ?", (device_id,)
            ).fetchone()
            if row is None:
                raise NotFoundError("balança não encontrada")
            used = conn.execute(
                "SELECT 1 FROM measurement WHERE device_id = ? LIMIT 1", (device_id,)
            ).fetchone()
            if used is not None:
                raise ConflictError(
                    "balança com medições não pode ser excluída; desative-a em vez disso"
                )
            conn.execute("DELETE FROM device WHERE id = ?", (device_id,))

    def list_device_routes(self) -> list[dict]:
        """Rotas habilitadas para o coletor: endereço -> dono/protocolo."""
        with self._read() as conn:
            rows = conn.execute(
                "SELECT d.ble_address, d.profile_id, d.id AS device_id, d.protocol, "
                "d.service_uuid FROM device d WHERE d.enabled = 1"
            ).fetchall()
        return [
            {
                "address": r["ble_address"].upper(),
                "profile_id": int(r["profile_id"]),
                "device_id": int(r["device_id"]),
                "protocol": r["protocol"],
                "service_uuid": (r["service_uuid"] or SCALE_SERVICE_UUID).lower(),
            }
            for r in rows
        ]

    # -- configurações por usuário (ex.: Wu experimental) -----------------------
    def wu_experimental_enabled(self, user_id: int = 1) -> tuple[bool, str]:
        """(habilitado, fonte): preferência salva do usuário > env inicial."""
        if user_id in self._wu_saved_cache:
            return self._wu_saved_cache[user_id], "saved"
        try:
            with self._read() as conn:
                row = conn.execute(
                    "SELECT value FROM user_setting WHERE user_id = ? AND key = 'wu_experimental'",
                    (user_id,),
                ).fetchone()
        except sqlite3.Error:
            return self.enable_wu_experimental, "environment"
        if row is None:
            return self.enable_wu_experimental, "environment"
        enabled = row["value"] == "1"
        self._wu_saved_cache[user_id] = enabled
        return enabled, "saved"

    def set_wu_experimental(self, enabled: bool, user_id: int = 1) -> None:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO user_setting (user_id, key, value, updated_at) VALUES "
                "(?, 'wu_experimental', ?, ?) ON CONFLICT(user_id, key) DO UPDATE SET "
                "value = excluded.value, updated_at = excluded.updated_at",
                (user_id, "1" if enabled else "0", _now_iso()),
            )
        self._wu_saved_cache[user_id] = bool(enabled)

    # -- medições -----------------------------------------------------------
    @staticmethod
    def _official_exists(
        conn: sqlite3.Connection,
        profile_id: int,
        local_day: str,
        exclude_id: str | None = None,
    ) -> bool:
        query = (
            "SELECT 1 FROM measurement WHERE profile_id = ? AND local_day = ? "
            "AND classification = 'official'"
        )
        params: list = [profile_id, local_day]
        if exclude_id is not None:
            query += " AND id != ?"
            params.append(exclude_id)
        return conn.execute(query, params).fetchone() is not None

    def _write_estimates(
        self,
        conn: sqlite3.Connection,
        measurement_id: str,
        *,
        profile_row: sqlite3.Row,
        weight_kg: float,
        impedance_ohm: int | None,
        local_day: str,
    ) -> None:
        birth_raw = profile_row["birth_date"]
        age_years = None
        if birth_raw:
            try:
                age_years = age_at(
                    date.fromisoformat(str(birth_raw)), date.fromisoformat(local_day)
                )
            except ValueError:
                age_years = None
        results = compute_estimates(
            weight_kg=weight_kg,
            height_cm=profile_row["height_cm"],
            age_years=age_years,
            sex_parameter=profile_row["sex_parameter"],
            impedance_ohm=impedance_ohm,
            enable_wu=self.wu_experimental_enabled(int(profile_row["user_id"]))[0],
        )
        now = _now_iso()
        for r in results:
            conn.execute(
                "INSERT INTO estimate (measurement_id, metric_key, model_id, "
                "model_version, value, unit, status, reason, inputs_json, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    measurement_id,
                    r.metric_key,
                    r.model_id,
                    r.model_version,
                    r.value,
                    r.unit,
                    r.status,
                    r.reason,
                    json.dumps(r.inputs),
                    now,
                ),
            )

    def _insert_measurement(
        self,
        conn: sqlite3.Connection,
        *,
        profile_id: int,
        device_id: int | None,
        session_id: str | None,
        measured_at: datetime,
        timezone_name: str,
        weight_kg: float,
        impedance_ohm: int | None,
        source: str,
        classification: str | None,
        raw_payload_hex: str | None,
        rssi_dbm: int | None,
    ) -> str:
        local_day = _local_day(measured_at, timezone_name)
        official_taken = self._official_exists(conn, profile_id, local_day)
        if classification is None:
            classification = "extra" if official_taken else "official"
        elif classification == "official" and official_taken:
            raise ConflictError("já existe uma medição oficial neste dia")
        mid = str(uuid4())
        now = _now_iso()
        conn.execute(
            "INSERT INTO measurement (id, profile_id, device_id, session_id, "
            "measured_at_utc, local_day, timezone_at_capture, weight_kg, impedance_ohm, "
            "source, classification, raw_payload_hex, rssi_dbm, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                mid,
                profile_id,
                device_id,
                session_id,
                _iso_z(measured_at),
                local_day,
                timezone_name,
                float(weight_kg),
                impedance_ohm,
                source,
                classification,
                raw_payload_hex,
                rssi_dbm,
                now,
                now,
            ),
        )
        profile_row = conn.execute(
            "SELECT * FROM profile WHERE id = ?", (profile_id,)
        ).fetchone()
        assert profile_row is not None
        self._write_estimates(
            conn,
            mid,
            profile_row=profile_row,
            weight_kg=float(weight_kg),
            impedance_ohm=impedance_ohm,
            local_day=local_day,
        )
        return mid

    @staticmethod
    def _estimates(conn: sqlite3.Connection, measurement_id: str) -> list[dict]:
        rows = conn.execute(
            "SELECT metric_key, model_id, model_version, value, unit, status, reason, "
            "inputs_json FROM estimate WHERE measurement_id = ? ORDER BY metric_key",
            (measurement_id,),
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            try:
                d["inputs"] = json.loads(d.pop("inputs_json"))
            except (TypeError, ValueError):
                d["inputs"] = {}
            result.append(d)
        return result

    def _serialize(
        self, conn: sqlite3.Connection, row: sqlite3.Row, *, detail: bool = False
    ) -> dict:
        result = {
            "id": row["id"],
            "device_id": row["device_id"],
            "session_id": row["session_id"],
            "measured_at": row["measured_at_utc"],
            "local_day": row["local_day"],
            "timezone_at_capture": row["timezone_at_capture"],
            "weight_kg": row["weight_kg"],
            "impedance_ohm": row["impedance_ohm"],
            "source": row["source"],
            "classification": row["classification"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "estimates": self._estimates(conn, row["id"]),
        }
        if detail:
            result["raw_payload_hex"] = row["raw_payload_hex"]
            result["rssi_dbm"] = row["rssi_dbm"]
        return result

    @staticmethod
    def _fetch(
        conn: sqlite3.Connection, mid: str, profile_id: int = 1
    ) -> sqlite3.Row:
        row = conn.execute(
            "SELECT * FROM measurement WHERE id = ? AND profile_id = ?",
            (mid, profile_id),
        ).fetchone()
        if row is None:
            raise NotFoundError(f"medição não encontrada: {mid}")
        return row

    def insert_session(
        self,
        session: CompletedSession,
        *,
        profile_id: int = 1,
        device_id: int | None = None,
        timezone_name: str,
    ) -> dict:
        with self._tx() as conn:
            existing = conn.execute(
                "SELECT id FROM measurement WHERE session_id = ?", (session.session_id,)
            ).fetchone()
            if existing is not None:
                mid = existing["id"]
            else:
                mid = self._insert_measurement(
                    conn,
                    profile_id=profile_id,
                    device_id=device_id,
                    session_id=session.session_id,
                    measured_at=session.measured_at,
                    timezone_name=timezone_name,
                    weight_kg=session.weight_kg,
                    impedance_ohm=session.impedance_ohm,
                    source="ble",
                    classification=None,
                    raw_payload_hex=session.raw_payload_hex,
                    rssi_dbm=session.rssi_dbm,
                )
        return self.get_measurement(mid, profile_id=profile_id)

    def create_manual(
        self,
        *,
        profile_id: int = 1,
        weight_kg: float,
        measured_at: datetime,
        timezone_name: str,
        impedance_ohm: int | None = None,
        classification: str | None = None,
    ) -> dict:
        with self._tx() as conn:
            mid = self._insert_measurement(
                conn,
                profile_id=profile_id,
                device_id=None,
                session_id=None,
                measured_at=measured_at,
                timezone_name=timezone_name,
                weight_kg=weight_kg,
                impedance_ohm=impedance_ohm,
                source="manual",
                classification=classification,
                raw_payload_hex=None,
                rssi_dbm=None,
            )
        return self.get_measurement(mid, profile_id=profile_id)

    def get_measurement(
        self, mid: str, *, profile_id: int = 1, detail: bool = False
    ) -> dict:
        with self._read() as conn:
            return self._serialize(
                conn, self._fetch(conn, mid, profile_id), detail=detail
            )

    def list_measurements(
        self,
        *,
        profile_id: int = 1,
        limit: int = 100,
        offset: int = 0,
        day_from: str | None = None,
        day_to: str | None = None,
        classification: str | None = None,
        source: str | None = None,
    ) -> list[dict]:
        clauses = ["profile_id = ?"]
        params: list = [profile_id]
        if day_from:
            clauses.append("local_day >= ?")
            params.append(day_from)
        if day_to:
            clauses.append("local_day <= ?")
            params.append(day_to)
        if classification:
            clauses.append("classification = ?")
            params.append(classification)
        if source:
            clauses.append("source = ?")
            params.append(source)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._read() as conn:
            rows = conn.execute(
                "SELECT * FROM measurement " + where
                + " ORDER BY measured_at_utc DESC, created_at DESC LIMIT ? OFFSET ?",
                [*params, int(limit), int(offset)],
            ).fetchall()
            return [self._serialize(conn, r) for r in rows]

    def update_measurement(
        self, mid: str, patch: dict, profile_id: int = 1
    ) -> dict:
        with self._tx() as conn:
            row = self._fetch(conn, mid, profile_id)
            data_fields = {"weight_kg", "impedance_ohm", "measured_at"} & patch.keys()
            if row["source"] == "ble" and data_fields:
                raise ConflictError(
                    "medição BLE é imutável; exclua e crie um registro manual"
                )
            new_classification = patch.get("classification", row["classification"])
            measured_at = patch.get("measured_at")
            timezone_name = patch.get("timezone_name") or row["timezone_at_capture"]
            if measured_at is not None or "timezone_name" in patch:
                if measured_at is None:
                    measured_at = datetime.fromisoformat(
                        row["measured_at_utc"].replace("Z", "+00:00")
                    )
                new_day = _local_day(measured_at, timezone_name)
                new_measured_iso = _iso_z(measured_at)
            else:
                new_day = row["local_day"]
                new_measured_iso = row["measured_at_utc"]
                timezone_name = row["timezone_at_capture"]
            if new_classification == "official" and self._official_exists(
                conn, row["profile_id"], new_day, exclude_id=mid
            ):
                conn.execute(
                    "UPDATE measurement SET classification = 'extra', updated_at = ? "
                    "WHERE profile_id = ? AND local_day = ? AND classification = 'official'",
                    (_now_iso(), row["profile_id"], new_day),
                )
            conn.execute(
                "UPDATE measurement SET classification = ?, weight_kg = ?, "
                "impedance_ohm = ?, measured_at_utc = ?, local_day = ?, "
                "timezone_at_capture = ?, updated_at = ? WHERE id = ?",
                (
                    new_classification,
                    patch.get("weight_kg", row["weight_kg"]),
                    patch.get("impedance_ohm", row["impedance_ohm"]),
                    new_measured_iso,
                    new_day,
                    timezone_name,
                    _now_iso(),
                    mid,
                ),
            )
            # Edição de dados em registro manual é ato explícito do usuário:
            # regrava as estimativas daquela linha. Só classificar, não.
            if row["source"] == "manual" and data_fields:
                conn.execute(
                    "DELETE FROM estimate WHERE measurement_id = ?", (mid,)
                )
                profile_row = conn.execute(
                    "SELECT * FROM profile WHERE id = ?", (row["profile_id"],)
                ).fetchone()
                assert profile_row is not None
                self._write_estimates(
                    conn,
                    mid,
                    profile_row=profile_row,
                    weight_kg=patch.get("weight_kg", row["weight_kg"]),
                    impedance_ohm=patch.get("impedance_ohm", row["impedance_ohm"]),
                    local_day=new_day,
                )
        return self.get_measurement(mid, profile_id=profile_id)

    def delete_measurement(self, mid: str, profile_id: int = 1) -> None:
        with self._tx() as conn:
            self._fetch(conn, mid, profile_id)
            conn.execute("DELETE FROM measurement WHERE id = ?", (mid,))

    # -- dashboard e trends ---------------------------------------------------
    @staticmethod
    def _trailing_average(
        points: list[tuple[str, float]], anchor_day: str
    ) -> tuple[float | None, int]:
        anchor = date.fromisoformat(anchor_day)
        start = anchor - timedelta(days=6)
        values = [
            w for d, w in points if start <= date.fromisoformat(d) <= anchor
        ]
        if not values:
            return None, 0
        return sum(values) / len(values), len(values)

    def dashboard(self, profile_id: int = 1) -> dict:
        with self._read() as conn:
            rows = conn.execute(
                "SELECT * FROM measurement WHERE profile_id = ? "
                "AND classification = 'official' "
                "ORDER BY measured_at_utc DESC, created_at DESC LIMIT 2",
                (profile_id,),
            ).fetchall()
            latest = self._serialize(conn, rows[0]) if rows else None
            previous = self._serialize(conn, rows[1]) if len(rows) > 1 else None
            points = conn.execute(
                "SELECT local_day, weight_kg FROM measurement "
                "WHERE profile_id = ? AND classification = 'official'",
                (profile_id,),
            ).fetchall()
        avg, count = (None, 0)
        if latest is not None:
            avg, count = self._trailing_average(
                [(r["local_day"], r["weight_kg"]) for r in points],
                latest["local_day"],
            )
        return {
            "latest_official": latest,
            "previous_official": previous,
            "weight_change_kg": (
                round(latest["weight_kg"] - previous["weight_kg"], 10)
                if latest is not None and previous is not None
                else None
            ),
            "trailing_7d_average_kg": avg,
            "trailing_7d_days": count,
        }

    def trends(
        self, day_from: date, day_to: date, profile_id: int = 1
    ) -> dict:
        window_start = day_from - timedelta(days=6)
        with self._read() as conn:
            rows = conn.execute(
                "SELECT local_day, weight_kg, impedance_ohm FROM measurement "
                "WHERE profile_id = ? AND classification = 'official' "
                "AND local_day >= ? AND local_day <= ? "
                "ORDER BY local_day ASC",
                (profile_id, window_start.isoformat(), day_to.isoformat()),
            ).fetchall()
        points = [(r["local_day"], r["weight_kg"]) for r in rows]
        days = []
        for r in rows:
            if date.fromisoformat(r["local_day"]) < day_from:
                continue
            avg, count = self._trailing_average(points, r["local_day"])
            days.append(
                {
                    "local_day": r["local_day"],
                    "weight_kg": r["weight_kg"],
                    "impedance_ohm": r["impedance_ohm"],
                    "trailing_7d_average_kg": avg,
                    "trailing_7d_days": count,
                }
            )
        return {"from": day_from.isoformat(), "to": day_to.isoformat(), "days": days}

    def export_measurements(self, profile_id: int = 1) -> list[dict]:
        with self._read() as conn:
            rows = conn.execute(
                "SELECT * FROM measurement WHERE profile_id = ? "
                "ORDER BY measured_at_utc ASC, created_at ASC",
                (profile_id,),
            ).fetchall()
            return [self._serialize(conn, r, detail=True) for r in rows]

    def backup_to(self, dest_path: str) -> None:
        """Cópia consistente via SQLite backup API (segura com WAL ativo)."""
        from pathlib import Path

        Path(dest_path).parent.mkdir(parents=True, exist_ok=True)
        source = connect(self.db_path)
        dest = sqlite3.connect(dest_path)
        try:
            source.backup(dest)
            dest.commit()
        finally:
            dest.close()
            source.close()

"""Local API for the hospital UI. All durable records stay in SQLite."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import re
import secrets
import sys
from functools import lru_cache
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from FULL_CODE.backend.init_db import database_path, initialize
from FULL_CODE.backend.triage_contract import validate_triage_output

DB_PATH = initialize()
ENGINE: Engine = create_engine(f"sqlite:///{DB_PATH.as_posix()}", connect_args={"check_same_thread": False})
app = FastAPI(title="Chandrapuri Hospital Local API", docs_url=None, redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+):3000",
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

TABLE_COLUMNS: dict[str, set[str]] = {
    "visits": {"id", "visit_code", "created_at", "display_name", "age_years", "age_months", "sex", "pregnant", "arrival_mode", "vitals", "complaint", "known_conditions", "current_medications", "tags", "level", "department", "red_flags", "reasons", "rule_ids", "stage", "stage_changed_at", "stage_changed_by", "stage_changed_by_name", "visit_notes", "overridden", "override_reason", "provisional", "bed_id", "doctor_slot_id", "created_by"},
    "beds": {"id", "ward", "row_label", "label", "care_level", "equipment", "enabled", "status", "held_by", "held_by_name", "held_until", "visit_id"},
    "ambulance_trips": {"id", "ambulance_no", "patient_ref", "status", "lat", "lng", "updated_at", "token_hash", "expires_at", "created_by", "created_at"},
    "pre_arrival": {"id", "case_code", "created_at", "name", "age", "sex", "travel_mode", "emergency_types", "description", "self_sbp", "self_dbp", "self_hr", "transfer_note", "lat", "lng", "manual_address", "provisional_level", "stage", "arrived", "tracking_hash", "location_updated_at"},
    "audit_log": {"id", "at", "actor", "actor_name", "action", "target", "details"},
    "settings": {"key", "value"},
    "contact_messages": {"id", "created_at", "name", "topic", "message"},
    "transfer_requests": {"id", "reference_no", "visit_id", "visit_code", "patient_name", "patient_age", "patient_sex", "chief_complaint", "red_flags", "triage_level", "origin_hospital", "target_hospital", "clinical_indication", "transport_mode", "status", "created_at", "updated_at", "exited_at", "created_by", "updated_by_name"},
    "visit_exit_logs": {"id", "visit_id", "visit_code", "patient_name", "patient_age", "patient_sex", "triage_level", "department", "chief_complaint", "red_flags", "arrival_at", "exit_at", "disposition", "destination_hospital", "recorded_by"},
}
JSON_COLUMNS = {"vitals", "tags", "red_flags", "reasons", "rule_ids", "equipment", "emergency_types", "details", "value"}
PUBLIC_INSERTS = {"pre_arrival", "contact_messages"}
PUBLIC_INSERT_TIMES: dict[str, list[datetime]] = {}
VISIT_STAGES = {"on_the_way", "waiting", "called", "with_doctor", "in_bed", "completed", "left"}
CLOSED_STAGES = {"completed", "left"}
# A clinician moves each request forward; closed requests cannot be reopened.
TRANSFER_TRANSITIONS = {
    "pending_review": {"accepted", "declined", "cancelled"},
    "accepted": {"in_transit", "cancelled"},
    "in_transit": {"completed"},
}
TRAVEL_MODES = {"Ambulance", "Bike", "Auto", "Cab", "Private vehicle", "Walking", "Other"}
# The generic route may only do what the pages need. Everything else goes through a checked operation.
STAFF_WRITES = {
    "visits": {"insert", "update", "delete"}, "audit_log": {"insert"},
    "contact_messages": {"insert"}, "ambulance_trips": {"insert", "update"},
}
ADMIN_WRITES = {"beds": {"insert", "update", "upsert"}, "settings": {"upsert"}}
VISIT_EDITABLE = {"reasons", "visit_notes"}
# These clear when the patient is assessed or seen; nobody can dismiss them.
PATIENT_ALERTS = ("unassessed:", "level1:", "overdue:")
ALERT_ID = re.compile(r"[a-z0-9_-]{1,40}:[A-Za-z0-9 _:./-]{1,120}")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def db_json(value: Any) -> Any:
    return json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value


def decode_row(row: dict[str, Any]) -> dict[str, Any]:
    for key in JSON_COLUMNS & row.keys():
        if isinstance(row[key], str):
            try:
                row[key] = json.loads(row[key])
            except (ValueError, TypeError):
                pass
    return row


def session_for(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    with ENGINE.begin() as conn:
        row = conn.execute(text("""select s.staff_id, s.role, s.id from staff_sessions x
            join staff s on s.id=x.staff_id where x.token_hash=:hash and x.expires_at>:now"""),
            {"hash": token_hash, "now": now()}).mappings().first()
    return dict(row) if row else None


def current_staff(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    token = authorization[7:] if authorization and authorization.lower().startswith("bearer ") else None
    staff = session_for(token)
    if not staff:
        raise HTTPException(401, "Staff session required.")
    return staff


class LoginBody(BaseModel):
    staff_id: str
    password: str


class DemoRoleBody(BaseModel):
    role: str


class DbBody(BaseModel):
    action: str
    rows: list[dict[str, Any]] | dict[str, Any] | None = None
    columns: list[str] | None = None
    filters: list[dict[str, Any]] = Field(default_factory=list)
    orders: list[dict[str, Any]] = Field(default_factory=list)
    limit: int | None = None
    on_conflict: list[str] = Field(default_factory=list)
    ignore_duplicates: bool = False


class RpcBody(BaseModel):
    name: str
    args: dict[str, Any] = Field(default_factory=dict)


@app.on_event("startup")
def startup() -> None:
    with ENGINE.begin() as conn:
        conn.exec_driver_sql("""CREATE TABLE IF NOT EXISTS staff_sessions (
          token_hash TEXT PRIMARY KEY, staff_id TEXT NOT NULL REFERENCES staff(id), expires_at TEXT NOT NULL)""")
        conn.exec_driver_sql("""CREATE TABLE IF NOT EXISTS alert_states (
          alert_id TEXT PRIMARY KEY, acknowledged_by TEXT, assigned_role TEXT,
          resolved INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL)""")
        conn.exec_driver_sql("ALTER TABLE pre_arrival ADD COLUMN location_updated_at TEXT") if not _has_column(conn, "pre_arrival", "location_updated_at") else None
        conn.exec_driver_sql("ALTER TABLE pre_arrival ADD COLUMN tracking_hash TEXT") if not _has_column(conn, "pre_arrival", "tracking_hash") else None
        conn.exec_driver_sql("ALTER TABLE visits ADD COLUMN doctor_slot_id INTEGER") if not _has_column(conn, "visits", "doctor_slot_id") else None


def _has_column(conn, table: str, name: str) -> bool:
    return any(row[1] == name for row in conn.exec_driver_sql(f"PRAGMA table_info({table})"))


@app.get("/api/health")
def health():
    with ENGINE.connect() as conn:
        conn.execute(text("select 1"))
    return {"status": "ok", "database": "local SQLite"}


@app.post("/api/auth/login")
def login(body: LoginBody):
    staff_id = body.staff_id.strip().lower()
    with ENGINE.begin() as conn:
        row = conn.execute(text("select * from staff where lower(staff_id)=:id"), {"id": staff_id}).mappings().first()
        if not row or not _verify_password(body.password, row["password_hash"]):
            failure = True
        else:
            failure = False
        if failure:
            conn.execute(text("insert into audit_log(at,actor_name,action,target) values(:at,:name,'login_failure','local-login')"), {"at": now(), "name": staff_id[:80]})
        else:
            token = secrets.token_urlsafe(32)
            expires = (datetime.now(timezone.utc) + timedelta(hours=10)).isoformat()
            conn.execute(text("insert into staff_sessions(token_hash,staff_id,expires_at) values(:hash,:id,:expires)"), {"hash": hashlib.sha256(token.encode()).hexdigest(), "id": row["id"], "expires": expires})
            conn.execute(text("insert into audit_log(at,actor,actor_name,action,target) values(:at,:actor,:name,'login_success','local-login')"), {"at": now(), "actor": row["id"], "name": row["staff_id"]})
    if failure:
        raise HTTPException(401, "Wrong ID or password")
    user = {"id": row["id"], "email": f"{row['staff_id']}@local.hospital", "user_metadata": {"staff_id": row["staff_id"]}, "app_metadata": {"role": row["role"]}}
    return {"access_token": token, "expires_at": expires, "user": user}


@app.post("/api/auth/demo-role")
def demo_role(body: DemoRoleBody, request: Request):
    """Passwordless roles are for synthetic demos on the same computer only."""
    try:
        client_ip = ipaddress.ip_address(request.client.host if request.client else "")
    except ValueError:
        raise HTTPException(403, "Local demo access only.")
    if not client_ip.is_loopback or body.role not in {"nurse", "admin"}:
        raise HTTPException(403, "Local demo access only.")

    staff_id = f"demo-{body.role}"
    token = secrets.token_urlsafe(32)
    stamp = now()
    expires = (datetime.now(timezone.utc) + timedelta(hours=10)).isoformat()
    with ENGINE.begin() as conn:
        row = conn.execute(text("SELECT id FROM staff WHERE staff_id=:staff_id"), {"staff_id": staff_id}).first()
        if row:
            staff_uuid = row[0]
        else:
            staff_uuid = str(uuid4())
            conn.execute(text("INSERT INTO staff(id,staff_id,password_hash,role,created_at) VALUES(:id,:staff_id,:password_hash,:role,:created_at)"), {
                "id": staff_uuid, "staff_id": staff_id,
                "password_hash": _hash_password(secrets.token_urlsafe(32)),
                "role": body.role, "created_at": stamp,
            })
        conn.execute(text("INSERT INTO staff_sessions(token_hash,staff_id,expires_at) VALUES(:token_hash,:staff_id,:expires_at)"), {
            "token_hash": hashlib.sha256(token.encode()).hexdigest(),
            "staff_id": staff_uuid, "expires_at": expires,
        })
        conn.execute(text("INSERT INTO audit_log(at,actor,actor_name,action,target) VALUES(:at,:actor,:name,'demo_login','local-demo')"), {
            "at": stamp, "actor": staff_uuid, "name": staff_id,
        })
        role = body.role
    user = {"id": staff_uuid, "email": f"{staff_id}@local.hospital", "user_metadata": {"staff_id": staff_id}, "app_metadata": {"role": role}}
    return {"access_token": token, "expires_at": expires, "user": user}


@app.get("/api/auth/session")
def get_session(staff=Depends(current_staff), authorization: str | None = Header(default=None)):
    token = authorization[7:]
    with ENGINE.connect() as conn:
        row = conn.execute(text("select expires_at from staff_sessions where token_hash=:hash"), {"hash": hashlib.sha256(token.encode()).hexdigest()}).first()
    user = {"id": staff["id"], "email": f"{staff['staff_id']}@local.hospital", "user_metadata": {"staff_id": staff["staff_id"]}, "app_metadata": {"role": staff["role"]}}
    return {"access_token": token, "expires_at": row[0] if row else now(), "user": user}


@app.post("/api/auth/logout")
def logout(authorization: str | None = Header(default=None)):
    if authorization and authorization.lower().startswith("bearer "):
        with ENGINE.begin() as conn:
            conn.execute(text("delete from staff_sessions where token_hash=:hash"), {"hash": hashlib.sha256(authorization[7:].encode()).hexdigest()})
    return {"ok": True}


def _verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, salt, expected = encoded.split("$", 2)
        actual = hashlib.pbkdf2_hmac(algorithm, password.encode(), bytes.fromhex(salt), 310_000).hex()
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def _filters_sql(filters: list[dict[str, Any]], params: dict[str, Any], columns: set[str]) -> str:
    clauses = []
    for index, item in enumerate(filters):
        field, op, value = item.get("field"), item.get("op"), item.get("value")
        if field not in columns or op not in {"eq", "neq", "gt", "gte", "lt", "lte", "is", "in"}:
            raise HTTPException(400, "Invalid local database filter.")
        if op == "in":
            values = value if isinstance(value, list) else []
            if not values:
                clauses.append("1=0")
            else:
                names = []
                for n, val in enumerate(values):
                    key = f"f{index}_{n}"; params[key] = db_json(val); names.append(f":{key}")
                clauses.append(f'"{field}" IN ({",".join(names)})')
        else:
            symbol = {"eq": "=", "neq": "!=", "gt": ">", "gte": ">=", "lt": "<", "lte": "<=", "is": "IS"}[op]
            key = f"f{index}"; params[key] = db_json(value); clauses.append(f'"{field}" {symbol} :{key}')
    return " AND ".join(clauses) if clauses else "1=1"


@app.post("/api/db/{table}")
def db_operation(table: str, body: DbBody, request: Request, authorization: str | None = Header(default=None)):
    columns = TABLE_COLUMNS.get(table)
    if not columns:
        raise HTTPException(404, "Unknown local table.")
    token = authorization[7:] if authorization and authorization.lower().startswith("bearer ") else None
    staff = session_for(token)
    public_contact_insert = table == "contact_messages" and body.action == "insert" and staff is None
    if not staff and not public_contact_insert:
        raise HTTPException(401, "Staff session required.")
    if table in {"audit_log", "contact_messages"} and body.action == "select" and staff["role"] != "admin":
        raise HTTPException(403, "Admin role required.")
    if table == "audit_log" and body.action in {"update", "delete", "upsert"}:
        raise HTTPException(403, "Audit log is append-only.")
    params: dict[str, Any] = {}
    where = _filters_sql(body.filters, params, columns)
    if body.action == "select":
        selected = body.columns or ["*"]
        if selected != ["*"] and any(c not in columns for c in selected): raise HTTPException(400, "Invalid selected column.")
        projection = "*" if selected == ["*"] else ",".join(f'"{c}"' for c in selected)
        order = []
        for item in body.orders:
            if item.get("column") not in columns: raise HTTPException(400, "Invalid order column.")
            order.append(f'"{item["column"]}" {"DESC" if item.get("descending") else "ASC"}')
        sql = f'SELECT {projection} FROM "{table}" WHERE {where}' + (" ORDER BY " + ",".join(order) if order else "")
        if body.limit is not None: sql += " LIMIT " + str(max(0, min(2000, body.limit)))
        with ENGINE.connect() as conn:
            rows = [decode_row(dict(r)) for r in conn.execute(text(sql), params).mappings().all()]
        return {"data": rows}
    if table == "audit_log" and body.action == "insert" and staff["role"] not in {"nurse", "admin"}: raise HTTPException(403, "Staff role required.")
    if table == "pre_arrival" and body.action == "insert": raise HTTPException(400, "Use the protected create_pre_arrival operation.")
    rows = body.rows if isinstance(body.rows, list) else [body.rows] if body.rows else []
    if table == "visits":
        if body.action in {"update", "upsert"} and any(
            key in row for row in rows if isinstance(row, dict) for key in ("stage", "doctor_slot_id")
        ):
            raise HTTPException(400, "Use set_visit_stage to change a visit stage or doctor assignment.")
        if body.action in {"insert", "upsert"} and any(
            row.get("stage") == "with_doctor" or row.get("doctor_slot_id") is not None
            for row in rows if isinstance(row, dict)
        ):
            raise HTTPException(400, "Doctor assignments must be made through the queue workflow.")
        if body.action == "update" and any(key not in VISIT_EDITABLE for row in rows if isinstance(row, dict) for key in row):
            raise HTTPException(403, "Use the triage review to change an assessment.")
    if body.action in {"insert", "update", "upsert", "delete"} and body.action not in STAFF_WRITES.get(table, set()):
        if body.action not in ADMIN_WRITES.get(table, set()):
            raise HTTPException(403, "This record can only be changed through its own workflow.")
        if staff["role"] != "admin":
            raise HTTPException(403, "Admin role required.")
    if table == "settings" and body.action == "upsert" and not body.on_conflict:
        body.on_conflict = ["key"]  # Without this, saving a setting a second time fails.
    if body.action in {"insert", "upsert"}:
        if not rows: return {"data": []}
        inserted = []
        with ENGINE.begin() as conn:
            for row in rows:
                if public_contact_insert:
                    client_ip = request.client.host if request.client else "local"
                    cutoff = datetime.now(timezone.utc) - timedelta(minutes=10)
                    recent = [stamp for stamp in PUBLIC_INSERT_TIMES.get(client_ip, []) if stamp > cutoff]
                    if len(recent) >= 5: raise HTTPException(429, "Please wait before sending another message.")
                    message = str(row.get("message", ""))
                    if row.get("website") or not 3 <= len(message) <= 1000 or re.search(r"\d{10,}", message):
                        raise HTTPException(400, "Message is invalid.")
                    PUBLIC_INSERT_TIMES[client_ip] = [*recent, datetime.now(timezone.utc)]
                    row = {key: value for key, value in row.items() if key != "website"}
                if any(k not in columns for k in row): raise HTTPException(400, "Invalid local table field.")
                normalized = {k: db_json(v) for k, v in row.items()}
                if table == "audit_log": normalized.update({"at": now(), "actor": staff["id"], "actor_name": staff["staff_id"]})
                if table == "contact_messages": normalized.setdefault("id", str(uuid4())); normalized.setdefault("created_at", now())
                if table == "ambulance_trips": normalized.setdefault("id", str(uuid4())); normalized.setdefault("created_at", now()); normalized.setdefault("updated_at", now())
                if table == "beds": normalized.setdefault("id", str(uuid4()))
                if table == "visits":
                    normalized.setdefault("stage_changed_at", now())
                    reasons = normalized.get("reasons")
                    if isinstance(reasons, str):
                        try: reasons = json.loads(reasons)
                        except ValueError: reasons = {}
                    if isinstance(reasons, dict) and reasons.get("visit_code"):
                        normalized.setdefault("visit_code", reasons["visit_code"])
                keys = list(normalized)
                if body.action == "upsert" and body.on_conflict:
                    if any(k not in columns for k in body.on_conflict): raise HTTPException(400, "Invalid conflict field.")
                    verb = "INSERT OR IGNORE" if body.ignore_duplicates else "INSERT"
                    quoted_keys = ",".join('"' + k + '"' for k in keys)
                    sql = f' {verb} INTO "{table}" ({quoted_keys}) VALUES ({",".join(f":{k}" for k in keys)})'
                    if not body.ignore_duplicates: sql += " ON CONFLICT(" + ",".join(f'"{c}"' for c in body.on_conflict) + ") DO UPDATE SET " + ",".join(f'"{k}"=excluded."{k}"' for k in keys if k not in body.on_conflict)
                else:
                    quoted_keys = ",".join('"' + k + '"' for k in keys)
                    sql = f'INSERT INTO "{table}" ({quoted_keys}) VALUES ({",".join(f":{k}" for k in keys)})'
                conn.execute(text(sql), normalized)
                inserted.append(decode_row(dict(normalized)))
        return {"data": inserted}
    if body.action == "update":
        if not body.filters: raise HTTPException(400, "Updates require a row filter.")
        row = body.rows if isinstance(body.rows, dict) else {}
        if any(k not in columns for k in row): raise HTTPException(400, "Invalid local table field.")
        if not row: return {"data": []}
        values = {f"v_{k}": db_json(v) for k, v in row.items()}; params.update(values)
        set_sql = ",".join(f'"{k}"=:v_{k}' for k in row)
        with ENGINE.begin() as conn:
            result = conn.execute(text(f'UPDATE "{table}" SET {set_sql} WHERE {where}'), params)
        return {"data": [{**row, "_updated": result.rowcount}]}
    if body.action == "delete":
        if not body.filters: raise HTTPException(400, "Deletes require a row filter.")
        # Only a visit whose first audit entry failed may be removed; a recorded visit is permanent.
        with ENGINE.begin() as conn:
            conn.execute(text(f'DELETE FROM "visits" WHERE {where} AND NOT EXISTS (SELECT 1 FROM audit_log WHERE target="visits"."id")'), params)
        return {"data": []}
    raise HTTPException(400, "Unknown local database operation.")


def _audit(conn, staff: dict[str, Any], action: str, target: str, details: dict[str, Any]) -> None:
    conn.execute(text("""INSERT INTO audit_log(at,actor,actor_name,action,target,details)
        VALUES(:at,:actor,:name,:action,:target,:details)"""), {
        "at": now(), "actor": staff["id"], "name": staff["staff_id"], "action": action,
        "target": target, "details": json.dumps(details, ensure_ascii=False),
    })


def _close_visit(conn, visit_id: str, stage: str, stamp: str, actor: str, destination: str | None = None) -> None:
    """Record one exit and send the patient's bed for cleaning. Call only for an open visit."""
    v = conn.execute(text("SELECT * FROM visits WHERE id=:id"), {"id": visit_id}).mappings().one()
    conn.execute(text("""INSERT INTO visit_exit_logs(visit_id,visit_code,patient_name,patient_age,patient_sex,triage_level,department,chief_complaint,red_flags,arrival_at,exit_at,disposition,destination_hospital,recorded_by)
      VALUES(:id,:code,:name,:age,:sex,:level,:dept,:complaint,:flags,:arrival,:exit,:disp,:dest,:actor)"""), {
        "id": v["id"], "code": v["visit_code"], "name": v["display_name"] or "Name not recorded",
        "age": v["age_years"], "sex": v["sex"], "level": v["level"], "dept": v["department"],
        "complaint": v["complaint"], "flags": v["red_flags"], "arrival": v["created_at"], "exit": stamp,
        "disp": "transferred" if destination else stage, "dest": destination, "actor": actor,
    })
    conn.execute(text("UPDATE beds SET status='cleaning',visit_id=NULL,held_by=NULL,held_by_name=NULL,held_until=NULL WHERE visit_id=:id"), {"id": visit_id})
    conn.execute(text("UPDATE visits SET bed_id=NULL WHERE id=:id"), {"id": visit_id})


def _optional_number(value: Any, low: float, high: float, label: str) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise HTTPException(400, f"{label} must be a number from {low} to {high}.")
    return value


@app.post("/api/rpc")
def rpc(body: RpcBody, request: Request, authorization: str | None = Header(default=None)):
    token = authorization[7:] if authorization and authorization.lower().startswith("bearer ") else None
    staff = session_for(token)
    name, args = body.name, body.args
    public_operations = {"create_pre_arrival", "get_case_status", "update_prearrival_location", "enable_prearrival_tracking", "driver_update"}
    if not staff and name not in public_operations:
        raise HTTPException(401, "Staff session required.")
    if name == "review_triage":
        if not staff or staff["role"] not in {"nurse", "admin"}:
            raise HTTPException(403, "Nurse or Admin access required.")
        decision = args.get("p_decision")
        level = args.get("p_level")
        reason = str(args.get("p_reason") or "").strip()
        visit_id = str(args.get("p_visit") or "")
        if decision not in {"confirm", "override", "flag"}:
            raise HTTPException(400, "Triage review decision is invalid.")
        if isinstance(level, bool) or not isinstance(level, int) or level not in range(1, 6):
            raise HTTPException(400, "Triage level must be from 1 to 5.")
        if not visit_id or not reason or len(reason) > 1000:
            raise HTTPException(400, "A visit and review reason are required.")
        # Serialize the revision and audit event so a saved decision cannot lose its history.
        with ENGINE.connect() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            try:
                previous = conn.execute(text("SELECT level FROM visits WHERE id=:id"), {"id": visit_id}).first()
                if not previous:
                    raise HTTPException(404, "Visit not found.")
                previous_level = str(previous[0]) if previous[0] is not None else None
                if decision == "confirm":
                    # An ABSTAIN or untriaged visit has no level to accept: a nurse must choose one.
                    if previous_level not in {"1", "2", "3", "4", "5"}:
                        raise HTTPException(409, "This visit has no assessed level. Use Override Level to record the nurse's assessment.")
                    if previous_level != str(level):
                        raise HTTPException(409, "The triage level changed since this page loaded. Refresh and review it again.")
                if decision == "flag":
                    # provisional=2 keeps the visit marked for a second clinician; the level is unchanged.
                    conn.execute(text("UPDATE visits SET provisional=2 WHERE id=:id"), {"id": visit_id})
                    _audit(conn, staff, "triage_flagged", visit_id, {"level": previous_level, "reason": reason})
                    conn.commit()
                    return {"data": {"level": previous_level, "overridden": False}}
                stamp = now()
                conn.execute(text("""UPDATE visits SET level=:level, overridden=:overridden,
                    override_reason=:reason, provisional=0 WHERE id=:id"""), {
                    "level": str(level), "overridden": 1 if decision == "override" else 0,
                    "reason": reason if decision == "override" else None, "id": visit_id,
                })
                details = json.dumps({
                    "decision": decision, "from_level": previous_level, "to_level": str(level),
                    "reason": reason,
                }, ensure_ascii=False)
                conn.execute(text("""INSERT INTO audit_log(at,actor,actor_name,action,target,details)
                    VALUES(:at,:actor,:name,:action,:target,:details)"""), {
                    "at": stamp, "actor": staff["id"], "name": staff["staff_id"],
                    "action": "triage_override" if decision == "override" else "triage_accepted",
                    "target": visit_id, "details": details,
                })
                conn.commit()
            except Exception:
                conn.rollback()
                raise
        return {"data": {"level": str(level), "overridden": decision == "override"}}

    if name in {"get_doctor_roster", "set_doctor_count", "set_visit_stage"}:
        if not staff or staff["role"] not in {"nurse", "admin"}:
            raise HTTPException(403, "Nurse or Admin access required.")
        # Immediate SQLite transactions serialize roster edits and doctor assignments.
        with ENGINE.connect() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            try:
                if name == "get_doctor_roster":
                    today = datetime.now().astimezone().date().isoformat()
                    row = conn.execute(text("SELECT value FROM settings WHERE key='doctor_roster'")).first()
                    roster = json.loads(row[0]) if row and row[0] else {}
                    if not isinstance(roster, dict) or roster.get("date") != today:
                        roster = {"date": today, "count": 0}
                    conn.commit()
                    return {"data": roster}

                if name == "set_doctor_count":
                    count = args.get("p_count")
                    if isinstance(count, bool) or not isinstance(count, int) or not 0 <= count <= 50:
                        raise HTTPException(400, "Doctor count must be a whole number from 0 to 50.")
                    occupied = conn.execute(text("SELECT COUNT(*) FROM visits WHERE stage='with_doctor'")).scalar_one()
                    if occupied:
                        raise HTTPException(409, "Doctor count is locked while a patient is with a doctor.")
                    today = datetime.now().astimezone().date().isoformat()
                    roster = {"date": today, "count": count}
                    conn.execute(text("INSERT INTO settings(key,value) VALUES('doctor_roster',:value) ON CONFLICT(key) DO UPDATE SET value=excluded.value"), {"value": json.dumps(roster)})
                    conn.execute(text("INSERT INTO audit_log(at,actor,actor_name,action,target,details) VALUES(:at,:actor,:name,'doctor_count_updated','doctor_roster',:details)"), {"at": now(), "actor": staff["id"], "name": staff["staff_id"], "details": json.dumps(roster)})
                    conn.commit()
                    return {"data": roster}

                visit_id, target_stage = args.get("p_visit"), args.get("p_stage")
                if target_stage not in VISIT_STAGES:
                    raise HTTPException(400, "Visit stage is invalid.")
                previous = conn.execute(text("SELECT stage,doctor_slot_id FROM visits WHERE id=:id"), {"id": visit_id}).first()
                if not previous:
                    raise HTTPException(404, "Visit not found.")
                doctor_slot = None
                if target_stage == "with_doctor" and previous[0] != "with_doctor":
                    today = datetime.now().astimezone().date().isoformat()
                    row = conn.execute(text("SELECT value FROM settings WHERE key='doctor_roster'")).first()
                    roster = json.loads(row[0]) if row and row[0] else {}
                    count = int(roster.get("count", 0)) if isinstance(roster, dict) and roster.get("date") == today else 0
                    if count < 1:
                        raise HTTPException(409, "Set the number of doctors on duty before assigning a patient.")
                    active = conn.execute(text("SELECT doctor_slot_id FROM visits WHERE stage='with_doctor' AND doctor_slot_id IS NOT NULL")).scalars().all()
                    used = {int(slot) for slot in active}
                    doctor_slot = next((slot for slot in range(1, count + 1) if slot not in used), None)
                    if doctor_slot is None:
                        raise HTTPException(409, "All doctors are occupied. A patient cannot be assigned yet.")
                elif target_stage == "with_doctor":
                    doctor_slot = previous[1]
                stamp = now()
                result = conn.execute(text("UPDATE visits SET stage=:stage,stage_changed_at=:at,stage_changed_by_name=:actor,doctor_slot_id=:slot WHERE id=:id"), {"stage": target_stage, "at": stamp, "actor": staff["staff_id"], "slot": doctor_slot if target_stage == "with_doctor" else None, "id": visit_id})
                if result.rowcount and target_stage in CLOSED_STAGES and previous[0] not in CLOSED_STAGES:
                    _close_visit(conn, visit_id, target_stage, stamp, staff["staff_id"])
                conn.commit()
                return {"data": result.rowcount == 1}
            except Exception:
                conn.rollback()
                raise
    with ENGINE.begin() as conn:
        if name == "hold_bed":
            until = (datetime.now(timezone.utc) + timedelta(seconds=90)).isoformat()
            result = conn.execute(text("UPDATE beds SET status='held',held_by=:actor,held_by_name=:name,held_until=:until WHERE id=:id AND enabled=1 AND (status='free' OR (status='held' AND held_until<=:now))"), {"actor": staff["id"], "name": args.get("p_name"), "until": until, "now": now(), "id": args.get("p_bed")})
            return {"data": result.rowcount == 1}
        if name == "cancel_bed":
            result = conn.execute(text("UPDATE beds SET status='free',held_by=NULL,held_by_name=NULL,held_until=NULL WHERE id=:id AND status='held' AND held_by=:actor"), {"id": args.get("p_bed"), "actor": staff["id"]})
            return {"data": result.rowcount == 1}
        if name == "confirm_bed":
            row = conn.execute(text("SELECT held_by,held_until FROM beds WHERE id=:id AND status='held'"), {"id": args.get("p_bed")}).first()
            if not row or row[0] != staff["id"] or not row[1] or row[1] < now(): return {"data": False}
            visit = conn.execute(text("SELECT stage FROM visits WHERE id=:id"), {"id": args.get("p_visit")}).first()
            if not visit or visit[0] in CLOSED_STAGES:
                raise HTTPException(409, "This visit is closed or no longer exists.")
            if conn.execute(text("SELECT 1 FROM beds WHERE visit_id=:id AND status='occupied'"), {"id": args.get("p_visit")}).first():
                raise HTTPException(409, "This patient already has a bed.")
            result = conn.execute(text("UPDATE beds SET status='occupied',visit_id=:visit,held_until=NULL WHERE id=:id AND held_by=:actor"), {"visit": args.get("p_visit"), "id": args.get("p_bed"), "actor": staff["id"]})
            conn.execute(text("UPDATE visits SET bed_id=:bed WHERE id=:id"), {"bed": args.get("p_bed"), "id": args.get("p_visit")})
            _audit(conn, staff, "bed_assigned", str(args.get("p_visit")), {"bed": args.get("p_bed")})
            return {"data": result.rowcount == 1}
        if name == "finish_cleaning":
            result = conn.execute(text("UPDATE beds SET status='free' WHERE id=:id AND status='cleaning' AND enabled=1"), {"id": args.get("p_bed")})
            if result.rowcount:
                _audit(conn, staff, "bed_cleaned", str(args.get("p_bed")), {})
            return {"data": result.rowcount == 1}
        if name == "list_alert_states":
            return {"data": [dict(r) for r in conn.execute(text("SELECT * FROM alert_states")).mappings()]}
        if name == "set_alert_state":
            alert_id, action, role = str(args.get("p_alert") or ""), args.get("p_action"), args.get("p_role")
            if not ALERT_ID.fullmatch(alert_id) or action not in {"acknowledge", "assign", "resolve"}:
                raise HTTPException(400, "Alert action is invalid.")
            if action == "resolve" and alert_id.startswith(PATIENT_ALERTS):
                raise HTTPException(409, "This alert clears when the patient is assessed or seen.")
            if action == "assign" and role not in {"Nurse", "Admin"}:
                raise HTTPException(400, "Alerts can be assigned to Nurse or Admin.")
            conn.execute(text("INSERT OR IGNORE INTO alert_states(alert_id,updated_at) VALUES(:id,:at)"), {"id": alert_id, "at": now()})
            column, value = {"acknowledge": ("acknowledged_by", staff["staff_id"]), "assign": ("assigned_role", role), "resolve": ("resolved", 1)}[action]
            conn.execute(text(f"UPDATE alert_states SET {column}=:value,updated_at=:at WHERE alert_id=:id"), {"value": value, "at": now(), "id": alert_id})
            _audit(conn, staff, f"alert_{action}", alert_id, {"role": role} if action == "assign" else {})
            return {"data": True}
        if name == "arrive_prearrival":
            row = conn.execute(text("SELECT * FROM pre_arrival WHERE id=:id"), {"id": args.get("p_case")}).mappings().first()
            if not row: raise HTTPException(404, "Arrival case unavailable.")
            # Claim the case first so a double click cannot register the same patient twice.
            claimed = conn.execute(text("UPDATE pre_arrival SET arrived=1,stage='arrived',lat=NULL,lng=NULL,tracking_hash=NULL WHERE id=:id AND arrived=0"), {"id": args.get("p_case")})
            if claimed.rowcount != 1: raise HTTPException(409, "Arrival case unavailable: it was already registered.")
            visit_id = str(uuid4()); code = "OPD-" + visit_id[:8].upper()
            # Keep the ticked symptoms: a "Chest pain" arrival must not reach the queue without a complaint.
            try: symptoms = json.loads(row["emergency_types"] or "[]")
            except ValueError: symptoms = []
            complaint = "; ".join([*(symptoms if isinstance(symptoms, list) else []), *filter(None, [row["description"]])])
            conn.execute(text("INSERT INTO visits(id,visit_code,created_at,display_name,age_years,sex,arrival_mode,complaint,stage,stage_changed_at) VALUES(:id,:code,:at,:name,:age,:sex,:mode,:complaint,'waiting',:at)"), {"id": visit_id, "code": code, "at": now(), "name": row["name"], "age": row["age"], "sex": row["sex"], "mode": row["travel_mode"], "complaint": complaint})
            _audit(conn, staff, "arrival_registered", visit_id, {"case_code": row["case_code"]})
            return {"data": visit_id}
        if name == "get_case_status":
            row = conn.execute(text("SELECT stage,provisional_level FROM pre_arrival WHERE case_code=:code"), {"code": args.get("p_code")}).mappings().first()
            return {"data": [dict(row)] if row else []}
        if name == "create_pre_arrival":
            case_code = secrets.token_hex(10); row_id = str(uuid4()); values = args
            description = str(values.get("p_description") or "")
            if values.get("p_honeypot") or len(description) > 1000:
                raise HTTPException(400, "Arrival details are invalid.")
            if any(re.search(r"\d{10,}", str(values.get(k) or "")) for k in ("p_description", "p_transfer_note", "p_manual_address")):
                raise HTTPException(400, "Free text cannot contain phone or identity numbers.")
            patient_name = str(values.get("p_name") or "").strip()
            age = values.get("p_age")
            if not 1 <= len(patient_name) <= 80 or isinstance(age, bool) or not isinstance(age, int) or not 0 <= age <= 120:
                raise HTTPException(400, "Enter a name and an age from 0 to 120.")
            if values.get("p_sex") not in {"M", "F", "Other"} or values.get("p_travel_mode") not in TRAVEL_MODES:
                raise HTTPException(400, "Choose a listed sex and travel mode.")
            types = values.get("p_emergency_types") or []
            if not isinstance(types, list) or len(types) > 10 or any(not isinstance(t, str) or len(t) > 40 for t in types):
                raise HTTPException(400, "Emergency types are invalid.")
            if any(len(str(values.get(k) or "")) > 500 for k in ("p_transfer_note", "p_manual_address")):
                raise HTTPException(400, "Notes and address must be 500 characters or fewer.")
            for key, low, high, label in (("p_self_sbp", 0, 400, "Systolic BP"), ("p_self_dbp", 0, 300, "Diastolic BP"), ("p_self_hr", 0, 400, "Heart rate"), ("p_lat", -90, 90, "Latitude"), ("p_lng", -180, 180, "Longitude")):
                _optional_number(values.get(key), low, high, label)
            recent = PUBLIC_INSERT_TIMES.get(request.client.host if request.client else "local", [])
            cutoff = datetime.now(timezone.utc) - timedelta(minutes=10)
            recent = [stamp for stamp in recent if stamp > cutoff]
            if len(recent) >= 5:
                raise HTTPException(429, "Please wait before submitting another arrival.")
            PUBLIC_INSERT_TIMES[request.client.host if request.client else "local"] = [*recent, datetime.now(timezone.utc)]
            conn.execute(text("""INSERT INTO pre_arrival(id,case_code,created_at,name,age,sex,travel_mode,emergency_types,description,self_sbp,self_dbp,self_hr,transfer_note,lat,lng,manual_address,provisional_level,stage,arrived)
              VALUES(:id,:code,:at,:name,:age,:sex,:mode,:types,:description,:sbp,:dbp,:hr,:note,:lat,:lng,:address,:level,'received',0)"""), {"id":row_id,"code":case_code,"at":now(),"name":patient_name,"age":age,"sex":values.get("p_sex"),"mode":values.get("p_travel_mode"),"types":db_json(values.get("p_emergency_types", [])),"description":values.get("p_description"),"sbp":values.get("p_self_sbp"),"dbp":values.get("p_self_dbp"),"hr":values.get("p_self_hr"),"note":values.get("p_transfer_note"),"lat":values.get("p_lat"),"lng":values.get("p_lng"),"address":values.get("p_manual_address"),"level":None})
            return {"data": [{"id": row_id, "case_code": case_code}]}
        if name == "update_prearrival_location":
            token_value = str(args.get("p_token", "")); token_hash = hashlib.sha256(token_value.encode()).hexdigest()
            _optional_number(args.get("p_lat"), -90, 90, "Latitude"); _optional_number(args.get("p_lng"), -180, 180, "Longitude")
            result = conn.execute(text("UPDATE pre_arrival SET lat=:lat,lng=:lng,location_updated_at=:at WHERE case_code=:code AND tracking_hash=:hash AND arrived=0"), {"lat":args.get("p_lat"),"lng":args.get("p_lng"),"at":now(),"code":args.get("p_code"),"hash":token_hash})
            return {"data": result.rowcount == 1}
        if name == "enable_prearrival_tracking":
            token_hash = str(args.get("p_token_hash", ""))
            if not re.fullmatch(r"[a-f0-9]{64}", token_hash): raise HTTPException(400, "Tracking token is invalid.")
            result = conn.execute(text("UPDATE pre_arrival SET tracking_hash=:hash WHERE case_code=:code AND arrived=0"), {"hash":token_hash,"code":args.get("p_code")})
            return {"data": result.rowcount == 1}
        if name == "driver_update":
            raw_token = str(args.get("p_token", "")); token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
            result = conn.execute(text("UPDATE ambulance_trips SET lat=:lat,lng=:lng,status=:status,updated_at=:at WHERE token_hash=:hash AND expires_at>:at AND status!='arrived'"), {"lat":args.get("p_lat"),"lng":args.get("p_lng"),"status":args.get("p_status","on_the_way"),"at":now(),"hash":token_hash})
            return {"data": result.rowcount == 1}
        if name == "create_transfer_request":
            if staff["role"] not in {"nurse", "admin"}: raise HTTPException(403, "Staff role required.")
            visit = conn.execute(text("SELECT * FROM visits WHERE id=:id"), {"id":args.get("p_visit")}).mappings().first()
            if not visit: raise HTTPException(404, "Visit not found.")
            if not visit["level"] or str(visit["level"]) == "ABSTAIN": raise HTTPException(400, "Complete triage before requesting transfer.")
            active = conn.execute(text("SELECT 1 FROM transfer_requests WHERE visit_id=:id AND status IN ('pending_review','accepted','in_transit')"), {"id":visit["id"]}).first()
            if active: raise HTTPException(409, "This visit already has an active transfer request.")
            transfer_id = str(uuid4()); reference = "TR-" + uuid4().hex[:8].upper(); stamp = now()
            conn.execute(text("""INSERT INTO transfer_requests(id,reference_no,visit_id,visit_code,patient_name,patient_age,patient_sex,chief_complaint,red_flags,triage_level,origin_hospital,target_hospital,clinical_indication,transport_mode,status,created_at,updated_at,created_by,updated_by_name)
              VALUES(:id,:ref,:visit,:code,:patient,:age,:sex,:complaint,:flags,:level,'Chandrapuri District Hospital',:target,:indication,:mode,'pending_review',:at,:at,:actor,:actor_name)"""), {"id":transfer_id,"ref":reference,"visit":visit["id"],"code":visit["visit_code"],"patient":visit["display_name"] or "Name not recorded","age":visit["age_years"],"sex":visit["sex"],"complaint":visit["complaint"],"flags":visit["red_flags"],"level":int(visit["level"]),"target":args.get("p_target_hospital"),"indication":args.get("p_indication"),"mode":args.get("p_transport_mode"),"at":stamp,"actor":staff["id"],"actor_name":staff["staff_id"]})
            return {"data": [{"id":transfer_id,"reference_no":reference}]}
        if name == "set_transfer_status":
            status = args.get("p_status")
            row = conn.execute(text("SELECT status,visit_id,target_hospital,origin_hospital FROM transfer_requests WHERE id=:id"), {"id": args.get("p_transfer")}).mappings().first()
            if not row or status not in TRANSFER_TRANSITIONS.get(row["status"], set()): return {"data": False}
            stamp = now()
            result = conn.execute(text("UPDATE transfer_requests SET status=:status,updated_at=:at,updated_by_name=:actor WHERE id=:id AND status=:previous"), {"status": status, "at": stamp, "actor": staff["staff_id"], "id": args.get("p_transfer"), "previous": row["status"]})
            if result.rowcount != 1: return {"data": False}
            if status == "in_transit":
                visit = conn.execute(text("SELECT stage FROM visits WHERE id=:id"), {"id": row["visit_id"]}).first()
                if visit and visit[0] not in CLOSED_STAGES:
                    conn.execute(text("UPDATE visits SET stage='left',stage_changed_at=:at,stage_changed_by_name=:actor,doctor_slot_id=NULL WHERE id=:id"), {"at": stamp, "actor": staff["staff_id"], "id": row["visit_id"]})
                    _close_visit(conn, row["visit_id"], "left", stamp, staff["staff_id"], row["target_hospital"])
                conn.execute(text("UPDATE transfer_requests SET exited_at=:at WHERE id=:id"), {"at": stamp, "id": args.get("p_transfer")})
            _audit(conn, staff, "transfer_status", str(args.get("p_transfer")), {"from": row["status"], "to": status})
            return {"data": True}
    raise HTTPException(404, "This local operation is not implemented.")


@lru_cache(maxsize=1)
def _local_predictor():
    from FULL_CODE.h1_triage import predict_portable
    predict_portable.load_bundle = lru_cache(maxsize=1)(predict_portable.load_bundle)
    return predict_portable.predict_payload


@app.post("/api/triage")
async def local_triage(request: Request, staff=Depends(current_staff)):
    """Run the existing portable model locally; no complaint leaves this computer."""
    try:
        payload = await request.json()
        if not isinstance(payload, dict): raise ValueError("invalid intake")
        model_path = ROOT / "FULL_CODE" / "h1_triage" / "models" / "portable"
        result = _local_predictor()(payload, model_dir=model_path)
        return validate_triage_output(result)
    except (ValueError, TypeError):
        raise HTTPException(400, "Please check the intake values.")
    except Exception as error:
        # Keep clinical text, disk paths, and model internals out of responses and logs.
        print(f"[local-triage] inference failed: {type(error).__name__}", flush=True)
        raise HTTPException(503, "The local triage model is unavailable.")


@app.post("/api/symptom-tags")
def local_symptom_tags(staff=Depends(current_staff)):
    """Gemini is intentionally unavailable in offline mode; local tags still run in the UI."""
    return {"available": False, "extraTags": [], "model": None, "reason": "Offline mode: no complaint text is sent to an external service."}


@app.post("/api/route-estimate")
def local_route_estimate(staff=Depends(current_staff)):
    """Do not invent a road route or live-traffic estimate without a local map graph."""
    raise HTTPException(503, "Offline road routing is not configured on this computer.")


def _hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000).hex()
    return f"sha256${salt.hex()}${digest}"


def hash_password_for_seed(password: str) -> str:
    return _hash_password(password)

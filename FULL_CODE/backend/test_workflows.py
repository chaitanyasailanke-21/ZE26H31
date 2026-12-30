"""Workflow rules that protect patients and records, tested through the HTTP API."""
from __future__ import annotations

from uuid import uuid4

import pytest


@pytest.fixture(scope="module")
def api(tmp_path_factory):
    """Bind the app to a temporary database, never the user's local file."""
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from FULL_CODE.backend import init_db

    patch = pytest.MonkeyPatch()
    patch.setenv("LOCALAPPDATA", str(tmp_path_factory.mktemp("hospital")))
    path = init_db.initialize()
    from FULL_CODE.backend.app import main

    engine = create_engine(f"sqlite:///{path.as_posix()}", connect_args={"check_same_thread": False})
    patch.setattr(main, "ENGINE", engine)
    with TestClient(main.app, client=("127.0.0.1", 50000)) as client:
        token = client.post("/api/auth/demo-role", json={"role": "nurse"}).json()["access_token"]
        client.headers["Authorization"] = f"Bearer {token}"
        yield client
    engine.dispose()
    patch.undo()


def admin(api):
    token = api.post("/api/auth/demo-role", json={"role": "admin"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def rpc(api, name, expected=200, **args):
    response = api.post("/api/rpc", json={"name": name, "args": args})
    assert response.status_code == expected, response.text
    return response.json().get("data")


def rows(api, table, **filters):
    body = {"action": "select", "filters": [{"field": k, "op": "eq", "value": v} for k, v in filters.items()]}
    response = api.post(f"/api/db/{table}", json=body)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def add_visit(api, level="3", stage="waiting"):
    visit_id = str(uuid4())
    response = api.post("/api/db/visits", json={"action": "insert", "rows": {
        "id": visit_id, "visit_code": f"OPD-{visit_id[:8].upper()}", "created_at": "2026-12-28T08:00:00+00:00",
        "display_name": "DEMO Patient", "age_years": 40, "sex": "F", "complaint": "DEMO", "level": level,
        "stage": stage, "provisional": 1,
    }})
    assert response.status_code == 200, response.text
    return visit_id


def assign_bed(api, visit_id):
    bed = rows(api, "beds", status="free")[0]["id"]
    assert rpc(api, "hold_bed", p_bed=bed, p_name="Nurse") is True
    assert rpc(api, "confirm_bed", p_bed=bed, p_visit=visit_id) is True
    return bed


@pytest.mark.parametrize("level", ["ABSTAIN", None])
def test_unassessed_visit_cannot_be_confirmed_as_a_level(api, level):
    visit = add_visit(api, level)
    rpc(api, "review_triage", 409, p_visit=visit, p_decision="confirm", p_level=3, p_reason="looks fine")
    assert rows(api, "visits", id=visit)[0]["level"] == level
    rpc(api, "review_triage", p_visit=visit, p_decision="override", p_level=2, p_reason="Nurse assessed in person")
    saved = rows(api, "visits", id=visit)[0]
    assert (saved["level"], saved["overridden"], saved["provisional"]) == ("2", 1, 0)


def test_confirm_never_changes_the_saved_level(api):
    visit = add_visit(api, "1")
    rpc(api, "review_triage", 409, p_visit=visit, p_decision="confirm", p_level=4, p_reason="stale page")
    rpc(api, "review_triage", p_visit=visit, p_decision="confirm", p_level=1, p_reason="agreed")
    assert rows(api, "visits", id=visit)[0]["level"] == "1"


def test_flag_for_second_review_is_saved_without_changing_level(api):
    visit = add_visit(api, "3")
    rpc(api, "review_triage", p_visit=visit, p_decision="flag", p_level=3, p_reason="second opinion")
    saved = rows(api, "visits", id=visit)[0]
    assert (saved["level"], saved["provisional"]) == ("3", 2)


def test_unknown_stage_is_rejected(api):
    visit = add_visit(api)
    rpc(api, "set_visit_stage", 400, p_visit=visit, p_stage="discharged")
    assert rows(api, "visits", id=visit)[0]["stage"] == "waiting"


def test_leaving_logs_one_exit_and_sends_bed_for_cleaning(api):
    visit = add_visit(api)
    bed = assign_bed(api, visit)
    second = rows(api, "beds", status="free")[0]["id"]
    rpc(api, "hold_bed", p_bed=second, p_name="Nurse")
    rpc(api, "confirm_bed", 409, p_bed=second, p_visit=visit)
    rpc(api, "cancel_bed", p_bed=second)

    rpc(api, "set_visit_stage", p_visit=visit, p_stage="completed")
    rpc(api, "set_visit_stage", p_visit=visit, p_stage="left")
    assert len(rows(api, "visit_exit_logs", visit_id=visit)) == 1
    saved = rows(api, "beds", id=bed)[0]
    assert (saved["status"], saved["visit_id"]) == ("cleaning", None)
    assert rpc(api, "hold_bed", p_bed=bed, p_name="Nurse") is False
    assert rpc(api, "finish_cleaning", p_bed=bed) is True
    assert rows(api, "beds", id=bed)[0]["status"] == "free"


def test_expired_hold_can_be_taken_over(api):
    bed = rows(api, "beds", status="free")[0]["id"]
    assert rpc(api, "hold_bed", p_bed=bed, p_name="A") is True
    assert rpc(api, "hold_bed", p_bed=bed, p_name="B") is False
    api.post("/api/db/beds", json={"action": "update", "rows": {"held_until": "2020-01-01T00:00:00+00:00"},
                                   "filters": [{"field": "id", "op": "eq", "value": bed}]}, headers=admin(api))
    assert rpc(api, "hold_bed", p_bed=bed, p_name="B") is True
    rpc(api, "cancel_bed", p_bed=bed)


def test_transfer_moves_forward_only_and_records_the_exit(api):
    visit = add_visit(api, "2")
    bed = assign_bed(api, visit)
    transfer = rpc(api, "create_transfer_request", p_visit=visit, p_target_hospital="DEMO Hospital",
                   p_indication="DEMO reason", p_transport_mode="Basic Life Support (BLS)")[0]["id"]
    for skipped in ("in_transit", "completed", "anything"):
        assert rpc(api, "set_transfer_status", p_transfer=transfer, p_status=skipped) is False
    assert rpc(api, "set_transfer_status", p_transfer=transfer, p_status="accepted") is True
    assert rpc(api, "set_transfer_status", p_transfer=transfer, p_status="in_transit") is True
    exits = rows(api, "visit_exit_logs", visit_id=visit)
    assert [(e["disposition"], e["destination_hospital"]) for e in exits] == [("transferred", "DEMO Hospital")]
    assert rows(api, "visits", id=visit)[0]["stage"] == "left"
    assert rows(api, "beds", id=bed)[0]["status"] == "cleaning"
    assert rows(api, "transfer_requests", id=transfer)[0]["exited_at"]
    assert rpc(api, "set_transfer_status", p_transfer=transfer, p_status="pending_review") is False


ARRIVAL = {"p_name": "DEMO Arrival", "p_age": 50, "p_sex": "M", "p_travel_mode": "Auto",
           "p_emergency_types": ["Chest pain"], "p_description": "DEMO"}


def test_pre_arrival_registers_once_and_stays_untriaged(api):
    # The public can submit a claimed level; the server must ignore it.
    case = rpc(api, "create_pre_arrival", **ARRIVAL, p_provisional_level="5")[0]
    assert rpc(api, "get_case_status", p_code=case["case_code"]) == [{"stage": "received", "provisional_level": None}]
    visit = rpc(api, "arrive_prearrival", p_case=case["id"])
    saved = rows(api, "visits", id=visit)[0]
    assert saved["level"] is None
    assert saved["complaint"] == "Chest pain; DEMO"
    rpc(api, "arrive_prearrival", 409, p_case=case["id"])


@pytest.mark.parametrize("bad", [{"p_name": " "}, {"p_age": 121}, {"p_age": "50"}, {"p_sex": "x"},
                                 {"p_travel_mode": "Rocket"}, {"p_lat": 91}, {"p_self_hr": "fast"}])
def test_pre_arrival_rejects_invalid_public_input(api, bad):
    rpc(api, "create_pre_arrival", 400, **{**ARRIVAL, **bad})


def test_alert_actions_are_saved_and_validated(api):
    rpc(api, "set_alert_state", p_alert="overdue:abc", p_action="acknowledge")
    rpc(api, "set_alert_state", p_alert="overdue:abc", p_action="assign", p_role="Admin")
    state = next(s for s in rpc(api, "list_alert_states") if s["alert_id"] == "overdue:abc")
    assert (state["acknowledged_by"], state["assigned_role"], state["resolved"]) == ("demo-nurse", "Admin", 0)
    rpc(api, "set_alert_state", 400, p_alert="overdue:abc", p_action="assign", p_role="Doctor")
    rpc(api, "set_alert_state", 400, p_alert="x", p_action="delete")


def test_a_busy_doctor_cannot_be_given_a_second_patient(api):
    rpc(api, "set_doctor_count", p_count=1)
    first, second = add_visit(api), add_visit(api)
    rpc(api, "set_visit_stage", p_visit=first, p_stage="with_doctor")
    rpc(api, "set_visit_stage", 409, p_visit=second, p_stage="with_doctor")
    rpc(api, "set_doctor_count", 409, p_count=2)
    rpc(api, "set_visit_stage", p_visit=first, p_stage="completed")
    assert rpc(api, "set_visit_stage", p_visit=second, p_stage="with_doctor") is True


def write(api, table, action, row=None, visit_id=None, headers=None):
    filters = [{"field": "id", "op": "eq", "value": visit_id}] if visit_id else []
    return api.post(f"/api/db/{table}", json={"action": action, "rows": row, "filters": filters}, headers=headers)


@pytest.mark.parametrize("change", [{"level": "5"}, {"provisional": 0}, {"red_flags": []}, {"bed_id": "x"}])
def test_an_assessment_changes_only_through_the_review(api, change):
    visit = add_visit(api, "1")
    before = rows(api, "visits", id=visit)[0]
    assert write(api, "visits", "update", change, visit).status_code == 403
    assert rows(api, "visits", id=visit)[0] == before
    assert write(api, "visits", "update", {"visit_notes": "DEMO"}, visit).status_code == 200


def test_records_cannot_be_rewritten_through_the_generic_route(api):
    for table in ("transfer_requests", "visit_exit_logs", "pre_arrival"):
        assert write(api, table, "delete", visit_id="x").status_code == 403
        assert write(api, table, "update", {"id": "y"}, "x").status_code == 403
    assert write(api, "beds", "update", {"enabled": 0}, "x").status_code == 403


def test_audit_entries_name_the_signed_in_person_and_protect_the_visit(api):
    visit = add_visit(api)
    entry = {"action": "patient_view", "target": visit, "actor": "someone", "actor_name": "Someone Else", "at": "2020-01-01"}
    assert write(api, "audit_log", "insert", entry).status_code == 200
    saved = api.post("/api/db/audit_log", headers=admin(api), json={
        "action": "select", "filters": [{"field": "target", "op": "eq", "value": visit}]}).json()["data"]
    assert [row["actor_name"] for row in saved] == ["demo-nurse"]
    assert saved[0]["actor"] != "someone" and not saved[0]["at"].startswith("2020")
    write(api, "visits", "delete", visit_id=visit)
    assert rows(api, "visits", id=visit)
    unaudited = add_visit(api)
    write(api, "visits", "delete", visit_id=unaudited)
    assert not rows(api, "visits", id=unaudited)


def test_patient_alerts_cannot_be_dismissed(api):
    for alert in ("unassessed:a", "level1:a", "overdue:a:L2"):
        rpc(api, "set_alert_state", 409, p_alert=alert, p_action="resolve")
    assert rpc(api, "set_alert_state", p_alert="full:icu:2026-12-28", p_action="resolve") is True


def test_queue_limits_can_be_saved_more_than_once(api):
    # Same request as the Settings page.
    for level2 in (9, 8):
        response = write(api, "settings", "upsert", {"key": "queue_wait_caps", "value": {"level2": level2}}, headers=admin(api))
        assert response.status_code == 200, response.text
    assert rows(api, "settings", key="queue_wait_caps")[0]["value"] == {"level2": 8}

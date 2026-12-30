from __future__ import annotations

import os
import statistics
import time


def test_http_triage_uses_portable_model_and_hard_safety_floor(tmp_path, monkeypatch):
    # Isolate the test database so it cannot touch the user's local SQLite file.
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from fastapi.testclient import TestClient
    from FULL_CODE.backend.app.main import app, startup

    # The demo sign-in accepts only loopback clients.
    client = TestClient(app, client=("127.0.0.1", 50000))
    startup()  # A client outside a `with` block does not run app startup.
    session = client.post("/api/auth/demo-role", json={"role": "nurse"})
    assert session.status_code == 200
    headers = {"Authorization": f"Bearer {session.json()['access_token']}"}
    scenarios = [
        {"intake": {"ageYears": 35, "complaint": "severe difficulty breathing"}, "floor": 2, "flag": "RF_RESP_DISTRESS"},
        {"intake": {"ageYears": 35, "complaint": "saans nahi aa rahi"}, "floor": 2, "flag": "RF_RESP_DISTRESS"},
        {"intake": {"ageYears": 35, "complaint": "सांस लेने में दिक्कत"}, "floor": 2, "flag": "RF_RESP_DISTRESS"},
        {"intake": {"ageYears": 35, "complaint": "pesticide ingestion"}, "floor": 2, "flag": "RF_POISONING"},
        {"intake": {"ageYears": 35, "complaint": "unconscious"}, "floor": 1, "flag": "RF_ALTERED_SENSORIUM"},
        {"intake": {"ageYears": 29, "sex": "female", "pregnant": "yes",
          "complaint": "severe headache and blurred vision",
          "vitals": {"bloodPressureSys": 165, "bloodPressureDia": 112}}, "floor": 2, "flag": "RF_ECLAMPSIA_SIGNS"},
        {"intake": {"ageYears": 29, "sex": "female", "pregnant": "yes",
          "complaint": "pregnancy bleeding"}, "floor": 2, "flag": "RF_PREGNANCY_BLEEDING"},
        {"intake": {"ageYears": 35, "complaint": "convulsing now"}, "floor": 1, "flag": "RF_SEIZURE"},
        {"intake": {"ageYears": 35, "complaint": "uncontrolled major bleeding"}, "floor": 1, "flag": "RF_SEVERE_BLEEDING"},
        {"intake": {"ageYears": 40, "complaint": "routine", "vitals": {"spO2": 84}}, "floor": 1},
        {"intake": {"ageYears": 42, "complaint": "routine", "vitals": {"bloodPressureSys": 40}},
         "floor": 1, "required_rule": "SBP_SHOCK_80"},
        {"intake": {"ageYears": 42, "complaint": "routine", "vitals": {"bloodPressureSys": 19}},
         "forbidden_rule": "SBP_SHOCK_80"},
        {"intake": {"ageYears": 42, "complaint": "routine", "vitals": {"bloodPressureSys": 261}},
         "forbidden_rule": "SBP_SHOCK_80"},
        {"intake": {"ageYears": 42, "complaint": "routine", "vitals": {"bloodPressureSys": 0, "bloodPressureDia": 0}},
         "forbidden_rule": "SBP_SHOCK_80"},
        {"intake": {"ageYears": 42, "complaint": "fever", "vitals": {"temperatureC": 96}},
         "forbidden_rule": "TEMP_HYPO_35"},
        {"intake": {"ageYears": 42, "complaint": "routine", "vitals": {"spO2": 999}},
         "forbidden_rule": "SPO2_CRITICAL_85"},
        {"intake": {"ageYears": 35, "complaint": "", "vitals": {"heartRate": 80}}, "floor": "ABSTAIN"},
        {"intake": {"ageYears": 35, "complaint": "", "vitals": {}}, "floor": "ABSTAIN"},
    ]
    elapsed_ms: list[float] = []
    for index, case in enumerate(scenarios):
        payload = {"visitId": f"DEMO-SAFETY-{index + 1}", **case["intake"]}
        started = time.perf_counter()
        response = client.post("/api/triage", json=payload, headers=headers)
        elapsed_ms.append((time.perf_counter() - started) * 1000)
        assert response.status_code == 200, response.text
        result = response.json()
        expected_floor = case.get("floor")
        if expected_floor == "ABSTAIN":
            assert result["level"] == "ABSTAIN"
            assert result["department"] == ""
        elif expected_floor is not None:
            assert int(result["level"]) <= expected_floor
            if expected_floor in (1, 2):
                assert result["department"] == "Emergency/Casualty"
        if case.get("flag"):
            assert case["flag"] in result["redFlags"]
        if case.get("required_rule"):
            assert case["required_rule"] in result["vitalRules"]
        if case.get("forbidden_rule"):
            assert case["forbidden_rule"] not in result["vitalRules"]

    # Print aggregate timings only; do not log scenario payloads or result IDs.
    assert len(elapsed_ms) == len(scenarios)
    print(
        "API_LATENCY_MS "
        f"median={statistics.median(elapsed_ms):.3f} "
        f"p95={sorted(elapsed_ms)[max(0, int(len(elapsed_ms) * 0.95) - 1)]:.3f} "
        f"n={len(elapsed_ms)}"
    )

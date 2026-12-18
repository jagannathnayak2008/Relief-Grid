import copy
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.agents.pipeline import generate_grounded_explanation
from app.db.run_store import (
    LOCAL_STORE_PATH,
    _IN_MEMORY_AGENT_RUNS,
    get_agent_run_by_id,
    update_agent_run_record,
)
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def _isolate_stage5_from_live_network():
    no_gemini = SimpleNamespace(is_gemini_configured=False, gemini_model="gemini-3.5-flash-lite")
    with (
        patch("app.agents.pipeline.get_settings", return_value=no_gemini),
        patch("app.db.run_store.get_supabase_client", return_value=None),
        patch("app.agents.pipeline.get_river_discharge", return_value={"available": True, "source": "open-meteo-flood", "fetched_at": "2026-12-18T10:00:00Z", "data": {"todayDischarge": 17.66, "peak7DayDischarge": 21.39, "unit": "m³/s"}}),
    ):
        yield


def _reset_store():
    _IN_MEMORY_AGENT_RUNS.clear()
    if LOCAL_STORE_PATH.exists():
        LOCAL_STORE_PATH.unlink()


def _create_sample_run(changes=None):
    with patch(
        "app.agents.pipeline.get_weather_context",
        return_value={"available": True, "source": "open-meteo", "rainMm": 0.5},
    ):
        resp = client.post(
            "/api/agent/run",
            json={
                "scenario_id": "scn-kestrel-flood-01",
                "goal": "Prepare coordinated flood relief plan",
                "changes": changes or [],
            },
        )
    assert resp.status_code == 200
    return resp.json()


def test_approve_refused_when_verification_failed_and_allowed_when_passed():
    _reset_store()
    ok_run = _create_sample_run()
    run_id = ok_run["run_id"]
    assert ok_run["verification"]["passed"] is True

    # Approve allowed when verification passes
    apr_resp = client.post(
        f"/api/runs/{run_id}/approval",
        json={"decision": "approve", "note": "Verified open routes", "approver_name": "Cmdr Rao"},
    )
    assert apr_resp.status_code == 200
    apr_data = apr_resp.json()["approval"]
    assert apr_data["decision"] == "approve"
    assert len(apr_data["plan_hash"]) == 64

    # Create a failing-verification run (zero water inventory)
    fail_run = _create_sample_run(
        changes=[
            {"type": "set_inventory", "warehouseId": w, "resource": "water", "amount": 0}
            for w in ("W1", "W2", "W3")
        ]
    )
    assert fail_run["verification"]["passed"] is False
    bad_apr = client.post(
        f"/api/runs/{fail_run['run_id']}/approval",
        json={"decision": "approve", "note": "Try anyway", "approver_name": "Cmdr Rao"},
    )
    assert bad_apr.status_code == 400
    assert "verification" in bad_apr.json()["detail"].lower()


def test_dispatch_guards_approval_hash_mismatch_and_double_dispatch():
    _reset_store()
    run = _create_sample_run()
    run_id = run["run_id"]

    # Refused without approval
    d0 = client.post(f"/api/runs/{run_id}/dispatch")
    assert d0.status_code == 400

    # Approve
    assert client.post(
        f"/api/runs/{run_id}/approval",
        json={"decision": "approve", "note": "Go", "approver_name": "Cmdr Priya"},
    ).status_code == 200

    # Mutate plan in store to force hash mismatch
    stored = copy.deepcopy(get_agent_run_by_id(run_id))
    stored["plan"]["zones"][0]["allocated"]["water"] += 1
    update_agent_run_record(run_id, stored)

    d_mismatch = client.post(f"/api/runs/{run_id}/dispatch")
    assert d_mismatch.status_code == 409
    assert "hash mismatch" in d_mismatch.json()["detail"].lower()

    # Re-approve updated plan and dispatch cleanly
    assert client.post(
        f"/api/runs/{run_id}/approval",
        json={"decision": "approve", "note": "Re-approved", "approver_name": "Cmdr Priya"},
    ).status_code == 200

    d1 = client.post(f"/api/runs/{run_id}/dispatch")
    assert d1.status_code == 200
    d1_data = d1.json()
    assert d1_data["status"] == "simulated"
    assert len(d1_data["orders"]) > 0
    assert all(o["status"] == "simulated" for o in d1_data["orders"])

    # Double dispatch refused
    d2 = client.post(f"/api/runs/{run_id}/dispatch")
    assert d2.status_code == 409


def test_reject_request_changes_and_revoke_before_dispatch():
    _reset_store()
    run = _create_sample_run()
    run_id = run["run_id"]

    # request_changes blocks dispatch
    req_ch = client.post(
        f"/api/runs/{run_id}/approval",
        json={"decision": "request_changes", "note": "Check Zone D", "approver_name": "Lead Sam"},
    )
    assert req_ch.status_code == 200
    assert client.post(f"/api/runs/{run_id}/dispatch").status_code == 400

    # reject blocks dispatch
    rej = client.post(
        f"/api/runs/{run_id}/approval",
        json={"decision": "reject", "note": "Hold", "approver_name": "Lead Sam"},
    )
    assert rej.status_code == 200
    assert client.post(f"/api/runs/{run_id}/dispatch").status_code == 400

    # approve then revoke before dispatch works
    assert client.post(
        f"/api/runs/{run_id}/approval",
        json={"decision": "approve", "note": "Approved", "approver_name": "Lead Sam"},
    ).status_code == 200
    rev = client.post(
        f"/api/runs/{run_id}/revoke-approval",
        json={"approver_name": "Lead Sam", "note": "Storm shift"},
    )
    assert rev.status_code == 200
    assert client.post(f"/api/runs/{run_id}/dispatch").status_code == 400

    # Re-approve + dispatch -> revoke after dispatch refused
    assert client.post(
        f"/api/runs/{run_id}/approval",
        json={"decision": "approve", "note": "Final go", "approver_name": "Lead Sam"},
    ).status_code == 200
    assert client.post(f"/api/runs/{run_id}/dispatch").status_code == 200
    assert client.post(f"/api/runs/{run_id}/revoke-approval").status_code == 400


def test_audit_events_order_and_risk_levels():
    _reset_store()
    run = _create_sample_run()
    run_id = run["run_id"]

    client.post(
        f"/api/runs/{run_id}/approval",
        json={"decision": "approve", "note": "Audit test", "approver_name": "Cmdr Lee"},
    )
    client.post(f"/api/runs/{run_id}/dispatch")
    client.post(f"/api/runs/{run_id}/audit-export", json={"actor": "Cmdr Lee", "format": "markdown"})

    run_audit = client.get(f"/api/runs/{run_id}/audit")
    assert run_audit.status_code == 200
    events = run_audit.json()
    types = [e["event_type"] for e in events]
    assert "plan_generated" in types
    assert "approval_granted" in types
    assert "dispatch_simulated" in types
    assert "export" in types

    by_type = {e["event_type"]: e for e in events}
    assert by_type["plan_generated"]["risk_level"] == "low"
    assert by_type["export"]["risk_level"] == "low"
    assert by_type["approval_granted"]["risk_level"] == "high"
    assert by_type["dispatch_simulated"]["risk_level"] == "high"

    high_only = client.get(f"/api/audit?risk_level=high&run_id={run_id}").json()
    assert len(high_only) == 2
    assert all(e["risk_level"] == "high" for e in high_only)


def test_agent_replan_with_baseline_run_id_and_explanation_fallback():
    _reset_store()
    baseline = _create_sample_run()
    baseline_id = baseline["run_id"]

    with patch(
        "app.agents.pipeline.get_weather_context",
        return_value={"available": True, "source": "open-meteo", "rainMm": 2.0},
    ):
        replan_resp = client.post(
            "/api/agent/run",
            json={
                "scenario_id": "scn-kestrel-flood-01",
                "baseline_run_id": baseline_id,
                "goal": "Replan with R2 closed and W2 disabled",
                "changes": [
                    {"type": "close_road", "roadId": "R2"},
                    {"type": "disable_warehouse", "warehouseId": "W2"},
                ],
            },
        )
    assert replan_resp.status_code == 200
    data = replan_resp.json()
    assert data["baseline_summary"]["run_id"] == baseline_id
    assert len(data["diff"]) > 0
    assert len(data["facts"]) > 0
    assert data["explanation"]
    assert any(t["tool"] == "detect_scenario_changes" for t in data["trace"])

    # Verify explanation falls back safely to facts when Gemini raises
    with patch("app.agents.pipeline.genai.Client") as mock_client:
        mock_client.return_value.models.generate_content.side_effect = RuntimeError("Gemini 503")
        expl = generate_grounded_explanation(
            ["Road R2 closed.", "Warehouse W2 disabled."],
            "gemini-2.5-flash",
            use_gemini=True,
        )
        assert "Road R2 closed." in expl
        assert "Warehouse W2 disabled." in expl


def test_approval_input_validation():
    _reset_store()
    run = _create_sample_run()
    run_id = run["run_id"]

    # Oversized note (> 500)
    assert client.post(
        f"/api/runs/{run_id}/approval",
        json={"decision": "approve", "note": "x" * 501, "approver_name": "Cmdr"},
    ).status_code == 422

    # Invalid decision
    assert client.post(
        f"/api/runs/{run_id}/approval",
        json={"decision": "force_send", "note": "ok", "approver_name": "Cmdr"},
    ).status_code == 422

    # Blank approver_name
    assert client.post(
        f"/api/runs/{run_id}/approval",
        json={"decision": "approve", "note": "ok", "approver_name": "   "},
    ).status_code == 400


def test_cors_strips_trailing_slash_and_supabase_readback_works():
    from app.config import Settings
    from app.db.run_store import get_agent_run_by_id, list_audit_events

    s = Settings(
        frontend_url="https://reliefgrid-demo.vercel.app/",
        cors_origins="http://localhost:5173/, http://localhost:5175/",
    )
    assert "https://reliefgrid-demo.vercel.app" in s.cors_origin_list
    assert "https://reliefgrid-demo.vercel.app/" not in s.cors_origin_list
    assert "http://localhost:5173" in s.cors_origin_list

    # Verify read-back works when local cache is cleared and Supabase returns rows
    fake_run = {"run_id": "run-supa-test", "status": "completed", "plan": {"id": "p1", "scenarioId": "scn-kestrel-flood-01", "zones": [], "metrics": {}}}
    class _FakeExec:
        def __init__(self, data):
            self.data = data
    class _FakeQuery:
        def __init__(self, data):
            self._data = data
        def select(self, *a, **kw): return self
        def eq(self, *a, **kw): return self
        def order(self, *a, **kw): return self
        def limit(self, *a, **kw): return self
        def execute(self): return _FakeExec(self._data)
    class _FakeClient:
        def table(self, name):
            if name == "decision_reports":
                return _FakeQuery([{"report_payload": fake_run}])
            if name == "audit_events":
                return _FakeQuery([{"id": "1", "run_id": "run-supa-test", "event_type": "plan_generated", "created_at": "2026-12-18T00:00:00Z", "actor": "system", "risk_level": "low", "detail": "ok"}])
            return _FakeQuery([])

    _reset_store()
    with patch("app.db.run_store.get_supabase_client", return_value=_FakeClient()):
        loaded = get_agent_run_by_id("run-supa-test")
        assert loaded is not None and loaded["run_id"] == "run-supa-test"
        aud = list_audit_events(run_id="run-supa-test")
        assert len(aud) == 1 and aud[0]["event_type"] == "plan_generated"

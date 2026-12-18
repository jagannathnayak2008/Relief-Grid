import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
from fastapi.testclient import TestClient
from google.adk.agents import LoopAgent, SequentialAgent

from app.agents.pipeline import build_reliefgrid_pipeline, run_agent_pipeline
from app.agents.tools import (
    allocate_relief_resources,
    approve_plan_and_exit_loop,
    calculate_resource_demand,
    calculate_zone_priorities,
    clear_river_discharge_cache,
    find_available_routes,
    get_disaster_scenario,
    get_river_discharge,
    get_weather_context,
    verify_relief_plan,
)
from app.agents.tracing import build_trace_from_events
from app.db.run_store import LOCAL_STORE_PATH
from app.engines.allocation_engine import allocate_relief_resources as engine_allocate
from app.engines.demand_engine import calculate_resource_demand as engine_demand
from app.engines.logistics_engine import find_available_routes as engine_routes
from app.engines.scenario_service import load_scenario_by_id
from app.engines.scoring_engine import calculate_zone_priorities as engine_priorities
from app.main import app

client = TestClient(app)


def _fake_tool_context(initial_state=None):
    return SimpleNamespace(
        state=dict(initial_state or {}),
        actions=SimpleNamespace(escalate=False, skip_summarization=False),
    )


def test_pipeline_order_and_loop_max_2():
    pipeline = build_reliefgrid_pipeline("gemini-2.5-flash")
    assert isinstance(pipeline, SequentialAgent)
    names = [a.name for a in pipeline.sub_agents]
    assert names == [
        "orchestrator_planner",
        "disaster_intelligence_agent",
        "demand_agent",
        "priority_agent",
        "logistics_agent",
        "allocate_review_loop",
        "orchestrator_reporter",
    ]
    loop = pipeline.sub_agents[5]
    assert isinstance(loop, LoopAgent)
    assert loop.max_iterations == 2
    assert [a.name for a in loop.sub_agents] == ["allocation_agent", "review_agent"]


def test_allocation_strategies_and_real_round1_fail_round2_pass():
    scenario = load_scenario_by_id("scn-kestrel-flood-01")
    priorities = engine_priorities(scenario["zones"])
    demand = engine_demand(scenario["zones"], days=2)
    routes = engine_routes(scenario["zones"], scenario["warehouses"], scenario["roads"])

    p_first = engine_allocate(
        priorities["zones"], demand["byZone"], scenario["warehouses"], routes["byZone"], strategy="priority_first"
    )
    bal = engine_allocate(
        priorities["zones"], demand["byZone"], scenario["warehouses"], routes["byZone"], strategy="balanced"
    )
    # priority_first starves Zone D (0 water), balanced guarantees >= 35% floor (28 water)
    assert p_first["byZone"]["D"]["allocated"]["water"] == 0
    assert bal["byZone"]["D"]["allocated"]["water"] >= 28

    # End-to-end tool loop verification: Round 1 fails -> Round 2 passes
    ctx = _fake_tool_context()
    get_disaster_scenario("scn-kestrel-flood-01", ctx)
    calculate_resource_demand(ctx)
    calculate_zone_priorities(ctx)
    find_available_routes(ctx)

    r1_alloc = allocate_relief_resources("priority_first", ctx)
    assert r1_alloc["round"] == 1
    r1_verify = verify_relief_plan(ctx)
    assert r1_verify["passed"] is False
    assert "reachable_zones_fairness_floor" in r1_verify["failedChecks"]

    r2_alloc = allocate_relief_resources("balanced", ctx)
    assert r2_alloc["round"] == 2
    r2_verify = verify_relief_plan(ctx)
    assert r2_verify["passed"] is True
    assert r2_verify["failedChecks"] == []

    exit_res = approve_plan_and_exit_loop(ctx)
    assert exit_res["loopExited"] is True
    assert ctx.actions.escalate is True


def test_weather_tool_success_timeout_and_failure():
    ctx = _fake_tool_context()
    ok_resp = MagicMock()
    ok_resp.json.return_value = {
        "current": {"time": "2026-12-18T05:00", "precipitation": 3.4, "rain": 3.4, "weather_code": 63, "wind_speed_10m": 12.1}
    }
    ok_resp.raise_for_status.return_value = None

    with patch("app.agents.tools.httpx.Client") as mock_cls:
        mock_cls.return_value.__enter__.return_value.get.return_value = ok_resp
        res = get_weather_context(3.195, 101.69, ctx)
        assert res["available"] is True
        assert res["precipitationMm"] == 3.4
        assert ctx.state["weather"]["available"] is True

    # Timeout -> retries once (total 2 calls) and returns available=False
    with patch("app.agents.tools.httpx.Client") as mock_cls:
        get_mock = mock_cls.return_value.__enter__.return_value.get
        get_mock.side_effect = httpx.ReadTimeout("timed out")
        res_timeout = get_weather_context(3.195, 101.69, ctx)
        assert get_mock.call_count == 2
        assert res_timeout["available"] is False
        assert "timed out" in res_timeout["error"]

    # Generic HTTP error -> returns available=False without raising
    with patch("app.agents.tools.httpx.Client") as mock_cls:
        mock_cls.return_value.__enter__.return_value.get.side_effect = RuntimeError("DNS failure")
        res_fail = get_weather_context(3.195, 101.69, ctx)
        assert res_fail["available"] is False
        assert "DNS failure" in res_fail["error"]


def test_trace_builder_with_fake_adk_events():
    fc = SimpleNamespace(id="call-1", name="allocate_relief_resources", args={"strategy": "priority_first"})
    fr = SimpleNamespace(id="call-1", name="allocate_relief_resources", response={"round": 1, "note": "x" * 600})
    ev_call = SimpleNamespace(
        author="allocation_agent",
        timestamp=1734500000.0,
        content=SimpleNamespace(parts=[SimpleNamespace(text="Allocating round 1")]),
        get_function_calls=lambda: [fc],
        get_function_responses=lambda: [],
    )
    ev_resp = SimpleNamespace(
        author="allocation_agent",
        timestamp=1734500001.0,
        content=None,
        get_function_calls=lambda: [],
        get_function_responses=lambda: [fr],
    )
    trace = build_trace_from_events([ev_call, ev_resp], step_timings_ms={"allocation_agent": 42}, retries_used=1)
    assert len(trace) == 1
    assert trace[0]["agent"] == "allocation_agent"
    assert trace[0]["tool"] == "allocate_relief_resources"
    assert trace[0]["arguments"] == {"strategy": "priority_first"}
    assert len(trace[0]["observation"]) <= 400
    assert trace[0]["status"] == "retried"
    assert trace[0]["review_round"] == 1
    assert trace[0]["duration_ms"] == 1000
    assert trace[0]["agentDurationMs"] == 42


def test_gemini_failure_retries_and_returns_degraded_fallback():
    fake_settings = SimpleNamespace(is_gemini_configured=True, gemini_model="gemini-2.5-flash")
    mock_exec = AsyncMock(side_effect=RuntimeError("503 Service Unavailable"))

    with (
        patch("app.agents.pipeline.get_settings", return_value=fake_settings),
        patch("app.agents.pipeline._execute_adk_once", mock_exec),
        patch("app.agents.pipeline.get_weather_context", return_value={"available": False, "error": "offline"}),
        patch("app.agents.pipeline.get_river_discharge", return_value={"available": False, "source": "open-meteo-flood", "fetched_at": "2026-12-18T10:00:00Z", "error": "offline"}),
    ):
        res = asyncio.run(run_agent_pipeline("scn-kestrel-flood-01", "Prepare flood plan"))
        assert mock_exec.call_count == 3  # initial + 2 retries
        assert res["degraded"] is True
        assert res["status"] == "degraded"
        assert res["verification"]["passed"] is True
        assert any("unavailable" in step["observation"].lower() for step in res["trace"])


def test_review_failing_after_2_rounds_sets_needs_human_attention():
    fake_settings = SimpleNamespace(is_gemini_configured=True, gemini_model="gemini-2.5-flash")
    scenario = load_scenario_by_id("scn-kestrel-flood-01")
    priorities = engine_priorities(scenario["zones"])
    demand = engine_demand(scenario["zones"], days=2)
    routes = engine_routes(scenario["zones"], scenario["warehouses"], scenario["roads"])
    allocation = engine_allocate(priorities["zones"], demand["byZone"], scenario["warehouses"], routes["byZone"], strategy="priority_first")

    fake_adk_out = {
        "events": [],
        "timings_ms": {},
        "state": {
            "scenario": scenario,
            "priorities": priorities,
            "demand": demand,
            "routes": routes,
            "allocation": allocation,
            "fairness": {"minCoverage": 0.0, "maxCoverage": 1.0, "gap": 1.0, "underServedZones": []},
            "verification": {"passed": False, "checks": [], "issues": ["Fairness floor unmet"], "inaccessibleZones": []},
            "review_rounds": [{"round": 1, "passed": False}, {"round": 2, "passed": False}],
            "step_plan": "1. Test",
            "final_report": "Needs human review.",
            "weather": {"available": True},
        },
    }

    with (
        patch("app.agents.pipeline.get_settings", return_value=fake_settings),
        patch("app.agents.pipeline._execute_adk_once", AsyncMock(return_value=fake_adk_out)),
    ):
        res = asyncio.run(run_agent_pipeline("scn-kestrel-flood-01", "Test unresolved review"))
        assert res["degraded"] is False
        assert res["status"] == "needs_human_attention"


def test_agent_run_and_get_run_endpoints_and_deterministic_plan_preserved():
    if LOCAL_STORE_PATH.exists():
        LOCAL_STORE_PATH.unlink()

    no_gemini_settings = SimpleNamespace(is_gemini_configured=False, gemini_model="gemini-3.5-flash-lite")
    with (
        patch("app.agents.pipeline.get_settings", return_value=no_gemini_settings),
        patch("app.db.run_store.get_supabase_client", return_value=None),
        patch("app.agents.pipeline.get_weather_context", return_value={"available": True, "source": "open-meteo", "rainMm": 1.2}),
        patch("app.agents.pipeline.get_river_discharge", return_value={"available": True, "source": "open-meteo-flood", "fetched_at": "2026-12-18T10:00:00Z", "data": {"todayDischarge": 17.66, "peak7DayDischarge": 21.39, "unit": "m³/s"}}),
    ):
        run_resp = client.post(
            "/api/agent/run",
            json={"scenario_id": "scn-kestrel-flood-01", "goal": "Prepare relief plan for Lower Delta"},
        )
    assert run_resp.status_code == 200
    data = run_resp.json()
    assert data["degraded"] is True  # Gemini disabled in mocked test settings
    assert data["verification"]["passed"] is True
    assert data["weather"]["available"] is True
    run_id = data["run_id"]

    fetch_resp = client.get(f"/api/agent/runs/{run_id}")
    assert fetch_resp.status_code == 200
    assert fetch_resp.json()["run_id"] == run_id

    list_resp = client.get("/api/agent/runs")
    assert list_resp.status_code == 200
    runs_list = list_resp.json()
    assert isinstance(runs_list, list)
    assert any(
        r["id"] == run_id
        and r["scenario"] == "scn-kestrel-flood-01"
        and r["degraded"] is True
        and r["verification_passed"] is True
        for r in runs_list
    )

    assert client.get("/api/agent/runs/nonexistent").status_code == 404
    assert client.post("/api/agent/run", json={"goal": "x" * 501}).status_code == 422

    # POST /api/plan remains purely deterministic
    det_resp = client.post("/api/plan", json={"scenario_id": "scn-kestrel-flood-01"})
    assert det_resp.status_code == 200
    assert det_resp.json()["plan"]["aiUsed"] is False


def test_verify_relief_plan_works_with_real_adk_state_object():
    from google.adk.sessions.state import State

    adk_ctx = SimpleNamespace(
        state=State({}, {}),
        actions=SimpleNamespace(escalate=False, skip_summarization=False),
    )
    get_disaster_scenario("scn-kestrel-flood-01", adk_ctx)
    calculate_resource_demand(adk_ctx)
    calculate_zone_priorities(adk_ctx)
    find_available_routes(adk_ctx)
    allocate_relief_resources("balanced", adk_ctx)
    ver = verify_relief_plan(adk_ctx)
    assert ver["passed"] is True


def test_trace_per_tool_durations_and_round_2_labelling():
    def _ev(author, ts, calls=None, resps=None, text=None):
        parts = [SimpleNamespace(text=text)] if text else []
        return SimpleNamespace(
            author=author,
            timestamp=ts,
            content=SimpleNamespace(parts=parts) if parts else None,
            get_function_calls=lambda c=calls: list(c or []),
            get_function_responses=lambda r=resps: list(r or []),
        )

    events = [
        _ev("disaster_intelligence_agent", 100.0, calls=[SimpleNamespace(id="c1", name="get_disaster_scenario", args={"scenario_id": "scn-kestrel-flood-01"})]),
        _ev("disaster_intelligence_agent", 100.2, resps=[SimpleNamespace(id="c1", name="get_disaster_scenario", response={"zoneCount": 5})]),
        _ev("disaster_intelligence_agent", 101.0, calls=[SimpleNamespace(id="c2", name="get_weather_context", args={"latitude": 3.2, "longitude": 101.7})]),
        _ev("disaster_intelligence_agent", 101.7, resps=[SimpleNamespace(id="c2", name="get_weather_context", response={"available": True, "rainMm": 0.0})]),
        _ev("allocation_agent", 103.0, calls=[SimpleNamespace(id="c3", name="allocate_relief_resources", args={"strategy": "priority_first"})]),
        _ev("allocation_agent", 103.1, resps=[SimpleNamespace(id="c3", name="allocate_relief_resources", response={"round": 1})]),
        _ev("review_agent", 104.0, calls=[SimpleNamespace(id="c4", name="verify_relief_plan", args={})]),
        _ev("review_agent", 104.25, resps=[SimpleNamespace(id="c4", name="verify_relief_plan", response={"passed": False})]),
        _ev("allocation_agent", 105.0, calls=[SimpleNamespace(id="c5", name="allocate_relief_resources", args={"strategy": "balanced"})]),
        _ev("allocation_agent", 105.15, resps=[SimpleNamespace(id="c5", name="allocate_relief_resources", response={"round": 2})]),
        _ev("review_agent", 106.0, calls=[SimpleNamespace(id="c6", name="verify_relief_plan", args={})]),
        _ev("review_agent", 106.3, resps=[SimpleNamespace(id="c6", name="verify_relief_plan", response={"passed": True})]),
        _ev("review_agent", 106.5, calls=[SimpleNamespace(id="c7", name="approve_plan_and_exit_loop", args={})]),
        _ev("review_agent", 106.55, resps=[SimpleNamespace(id="c7", name="approve_plan_and_exit_loop", response={"loopExited": True})]),
        _ev("orchestrator_reporter", 108.0, text="Concise simulated situation summary."),
    ]
    timings = {
        "disaster_intelligence_agent": 1800,
        "allocation_agent": 1100,
        "review_agent": 1900,
        "orchestrator_reporter": 1500,
    }
    trace = build_trace_from_events(events, step_timings_ms=timings)

    assert trace[0]["tool"] == "get_disaster_scenario" and trace[0]["duration_ms"] == 200
    assert trace[1]["tool"] == "get_weather_context" and trace[1]["duration_ms"] == 700
    assert trace[0]["duration_ms"] != trace[1]["duration_ms"]
    assert trace[0]["agentDurationMs"] == 1800 and trace[1]["agentDurationMs"] == 1800

    # Round 1 vs Round 2 labelling
    assert trace[2]["review_round"] == 1  # allocation R1
    assert trace[3]["review_round"] == 1  # review R1
    assert trace[4]["review_round"] == 2  # allocation R2
    assert trace[5]["review_round"] == 2  # review verify R2
    assert trace[6]["review_round"] == 2  # approve_plan_and_exit_loop R2

    # Final report keeps its real duration, not 1 ms
    assert trace[-1]["agent"] == "orchestrator_reporter"
    assert trace[-1]["duration_ms"] == 1500
    assert trace[-1]["agentDurationMs"] == 1500


def test_skip_detect_scenario_changes_and_planner_weather_instructions():
    from app.agents.tools import detect_scenario_changes

    p_no_changes = build_reliefgrid_pipeline("gemini-3.5-flash-lite", has_changes=False, thinking_budget=0)
    review_no_changes = p_no_changes.sub_agents[5].sub_agents[1]
    assert [t.__name__ for t in review_no_changes.tools] == ["verify_relief_plan", "approve_plan_and_exit_loop"]

    p_with_changes = build_reliefgrid_pipeline("gemini-3.5-flash-lite", has_changes=True, thinking_budget=0)
    review_with_changes = p_with_changes.sub_agents[5].sub_agents[1]
    assert "detect_scenario_changes" in [t.__name__ for t in review_with_changes.tools]

    ctx = _fake_tool_context({"pending_changes": []})
    res = detect_scenario_changes(ctx)
    assert res["skipped"] is True

    planner = p_no_changes.sub_agents[0]
    assert "disaster_intelligence_agent" in planner.instruction
    assert "flood-extent mapping" in planner.instruction

    intel = p_no_changes.sub_agents[1]
    assert "simulated" in intel.instruction.lower()
    assert "context only" in intel.instruction.lower()


def test_approval_banner_separates_run_and_approval_status():
    from pathlib import Path

    banner_path = Path(__file__).resolve().parents[2] / "frontend" / "src" / "components" / "ApprovalBanner.jsx"
    src = banner_path.read_text(encoding="utf-8")
    assert "Run: <strong>{runStatus}</strong>" in src
    assert "Approval: <strong>{approvalLabel}</strong>" in src
    assert "return 'pending'" in src
    assert "return 'approved'" in src
    assert "return 'rejected'" in src
    assert "return 'revoked'" in src
    assert "return 'dispatched'" in src


def test_river_discharge_tool_success_cache_timeout_and_failure():
    clear_river_discharge_cache()
    ctx = _fake_tool_context()
    ok_resp = MagicMock()
    ok_resp.json.return_value = {
        "daily_units": {"time": "iso8601", "river_discharge": "m³/s"},
        "daily": {
            "time": ["2026-12-18", "2026-12-19", "2026-12-20"],
            "river_discharge": [17.66, 21.39, 19.7],
        },
    }
    ok_resp.raise_for_status.return_value = None

    with patch("app.agents.tools.httpx.Client") as mock_cls:
        get_mock = mock_cls.return_value.__enter__.return_value.get
        get_mock.return_value = ok_resp
        res1 = get_river_discharge(3.195, 101.69, ctx)
        assert res1["available"] is True
        assert res1["source"] == "open-meteo-flood"
        assert res1["fetched_at"]
        assert res1["data"]["todayDischarge"] == 17.66
        assert res1["data"]["peak7DayDischarge"] == 21.39
        assert res1["data"]["cached"] is False
        assert get_mock.call_count == 1

        # Second call for same coordinate hits 15-minute cache without hitting HTTP
        res2 = get_river_discharge(3.195, 101.69, ctx)
        assert res2["available"] is True
        assert res2["data"]["cached"] is True
        assert get_mock.call_count == 1

    # Timeout -> retries once (total 2 HTTP attempts) and returns available=False
    clear_river_discharge_cache()
    with patch("app.agents.tools.httpx.Client") as mock_cls:
        get_mock = mock_cls.return_value.__enter__.return_value.get
        get_mock.side_effect = httpx.ReadTimeout("flood api timed out")
        res_timeout = get_river_discharge(3.195, 101.69, ctx)
        assert get_mock.call_count == 2
        assert res_timeout["available"] is False
        assert res_timeout["source"] == "open-meteo-flood"
        assert "timed out" in res_timeout["error"]

    # Generic HTTP/network failure -> 2 attempts, never crashes
    clear_river_discharge_cache()
    with patch("app.agents.tools.httpx.Client") as mock_cls:
        get_mock = mock_cls.return_value.__enter__.return_value.get
        get_mock.side_effect = RuntimeError("Flood API DNS failure")
        res_fail = get_river_discharge(3.195, 101.69, ctx)
        assert get_mock.call_count == 2
        assert res_fail["available"] is False
        assert "DNS failure" in res_fail["error"]


def test_pipeline_succeeds_and_allocations_unchanged_when_river_discharge_fails():
    fake_settings = SimpleNamespace(is_gemini_configured=False, gemini_model="gemini-3.5-flash-lite", gemini_thinking_budget=0)
    with (
        patch("app.agents.pipeline.get_settings", return_value=fake_settings),
        patch("app.db.run_store.get_supabase_client", return_value=None),
        patch("app.agents.pipeline.get_weather_context", return_value={"available": True, "source": "open-meteo", "rainMm": 0.1}),
        patch("app.agents.pipeline.get_river_discharge", return_value={"available": False, "source": "open-meteo-flood", "fetched_at": "2026-12-18T10:00:00Z", "error": "timeout"}),
    ):
        res_fail = asyncio.run(run_agent_pipeline("scn-kestrel-flood-01", "Prepare flood plan"))

    with (
        patch("app.agents.pipeline.get_settings", return_value=fake_settings),
        patch("app.db.run_store.get_supabase_client", return_value=None),
        patch("app.agents.pipeline.get_weather_context", return_value={"available": True, "source": "open-meteo", "rainMm": 0.1}),
        patch("app.agents.pipeline.get_river_discharge", return_value={"available": True, "source": "open-meteo-flood", "fetched_at": "2026-12-18T10:00:00Z", "data": {"todayDischarge": 999.9, "peak7DayDischarge": 1200.0, "unit": "m³/s"}}),
    ):
        res_ok = asyncio.run(run_agent_pipeline("scn-kestrel-flood-01", "Prepare flood plan"))

    assert res_fail["verification"]["passed"] is True
    assert res_fail["river_discharge"]["available"] is False
    assert res_fail["plan"]["metrics"] == res_ok["plan"]["metrics"]
    assert any(t["tool"] == "get_river_discharge" and t["status"] == "failed" for t in res_fail["trace"])
    assert all(t["noteSource"] == "system" for t in res_fail["trace"] if t.get("note"))


def test_agent_duration_measures_full_turn_including_model_time_and_note_source():
    from pathlib import Path

    def _ev(author, ts, calls=None, resps=None, text=None):
        parts = [SimpleNamespace(text=text)] if text else []
        return SimpleNamespace(
            author=author,
            timestamp=ts,
            content=SimpleNamespace(parts=parts) if parts else None,
            get_function_calls=lambda c=calls: list(c or []),
            get_function_responses=lambda r=resps: list(r or []),
        )

    # User message at t=100.0 starts Turn 1 (disaster_intelligence_agent):
    # - 2.5s initial model call before first function_call (100.0 -> 102.5)
    # - 0.4s tool call (102.5 -> 102.9)
    # - 1.3s post-tool model summary (102.9 -> 104.2) -> full turn = 4200 ms!
    # Then Turn 2 (allocation_agent round 1): 104.2 -> 106.0 = 1800 ms (tool = 100 ms)
    # Then Turn 3 (review_agent round 1): 106.0 -> 107.2 = 1200 ms (tool = 200 ms)
    # Then Turn 4 (allocation_agent round 2): 107.2 -> 108.5 = 1300 ms (tool = 150 ms)
    events = [
        _ev("user", 100.0, text="Plan flood relief"),
        _ev("disaster_intelligence_agent", 102.5, calls=[SimpleNamespace(id="c1", name="get_disaster_scenario", args={"scenario_id": "scn-kestrel-flood-01"})]),
        _ev("disaster_intelligence_agent", 102.9, resps=[SimpleNamespace(id="c1", name="get_disaster_scenario", response={"zoneCount": 5})]),
        _ev("disaster_intelligence_agent", 104.2, text="Simulated flood scenario loaded."),
        _ev("allocation_agent", 105.0, calls=[SimpleNamespace(id="c2", name="allocate_relief_resources", args={"strategy": "priority_first"})]),
        _ev("allocation_agent", 105.1, resps=[SimpleNamespace(id="c2", name="allocate_relief_resources", response={"round": 1})]),
        _ev("allocation_agent", 106.0, text="Allocated priority first."),
        _ev("review_agent", 106.6, calls=[SimpleNamespace(id="c3", name="verify_relief_plan", args={})]),
        _ev("review_agent", 106.8, resps=[SimpleNamespace(id="c3", name="verify_relief_plan", response={"passed": False})]),
        _ev("review_agent", 107.2, text="Failed fairness floor."),
        _ev("allocation_agent", 107.8, calls=[SimpleNamespace(id="c4", name="allocate_relief_resources", args={"strategy": "balanced"})]),
        _ev("allocation_agent", 107.95, resps=[SimpleNamespace(id="c4", name="allocate_relief_resources", response={"round": 2})]),
        _ev("allocation_agent", 108.5, text="Allocated balanced."),
    ]
    trace = build_trace_from_events(events)

    assert trace[0]["duration_ms"] == 400
    assert trace[0]["agentDurationMs"] == 4200  # includes 2.5s initial + 1.3s post-tool model time
    assert trace[0]["noteSource"] == "model"

    assert trace[1]["review_round"] == 1
    assert trace[1]["agentDurationMs"] == 1800  # Turn 2 only (not merged with Round 2)
    assert trace[2]["review_round"] == 1
    assert trace[2]["agentDurationMs"] == 1200
    assert trace[3]["review_round"] == 2
    assert trace[3]["agentDurationMs"] == 1300  # Turn 4 only

    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    assert "System note:" in (root / "frontend" / "src" / "components" / "AgentCard.jsx").read_text(encoding="utf-8")
    assert "System note:" in (root / "frontend" / "src" / "components" / "AgentTrace.jsx").read_text(encoding="utf-8")


def _sample_success_adk_out():
    scenario = load_scenario_by_id("scn-kestrel-flood-01")
    priorities = engine_priorities(scenario["zones"])
    demand = engine_demand(scenario["zones"], days=2)
    routes = engine_routes(scenario["zones"], scenario["warehouses"], scenario["roads"])
    allocation = engine_allocate(
        priorities["zones"],
        demand["byZone"],
        scenario["warehouses"],
        routes["byZone"],
        strategy="balanced",
    )
    ev = SimpleNamespace(
        author="orchestrator_reporter",
        timestamp=1734500005.0,
        content=SimpleNamespace(parts=[SimpleNamespace(text="Plan ready for human review.")]),
        get_function_calls=lambda: [],
        get_function_responses=lambda: [],
    )
    return {
        "events": [ev],
        "timings_ms": {"orchestrator_reporter": 500},
        "run_started_at": 1734500004.5,
        "state": {
            "scenario": scenario,
            "priorities": priorities,
            "demand": demand,
            "routes": routes,
            "allocation": allocation,
            "fairness": {"minCoverage": 0.4, "maxCoverage": 0.9, "gap": 0.5, "underServedZones": []},
            "verification": {"passed": True, "checks": [], "issues": [], "inaccessibleZones": []},
            "review_rounds": [{"round": 1, "strategy": "balanced", "passed": True, "issues": [], "checks": []}],
            "step_plan": "1. Load scenario -> 2. Demand -> 3. Priority -> 4. Logistics -> 5. Allocate -> 6. Verify",
            "final_report": "Verified balanced plan ready for human review.",
            "weather": {"available": True},
        },
    }


def test_rate_limit_429_retries_with_capped_delay_and_trace_entries():
    class _Fake429Error(Exception):
        def __init__(self, msg, retry_delay=None):
            super().__init__(msg)
            self.code = 429
            self.status = "RESOURCE_EXHAUSTED"
            self.details = {"error": {"details": [{"retryDelay": retry_delay}]}} if retry_delay else {}

    fake_settings = SimpleNamespace(
        is_gemini_configured=True,
        gemini_model="gemini-3-flash-preview",
        gemini_fallback_model="gemini-2.5-flash-lite",
        gemini_thinking_budget=0,
    )
    mock_sleep = AsyncMock()
    mock_exec = AsyncMock(
        side_effect=[
            _Fake429Error("429 RESOURCE_EXHAUSTED", retry_delay="45s"),
            _Fake429Error("429 RESOURCE_EXHAUSTED. Please retry in 8.4s."),
            _sample_success_adk_out(),
        ]
    )

    with (
        patch("app.agents.pipeline.get_settings", return_value=fake_settings),
        patch("app.agents.pipeline._execute_adk_once", mock_exec),
        patch("app.agents.pipeline.asyncio.sleep", mock_sleep),
    ):
        res = asyncio.run(run_agent_pipeline("scn-kestrel-flood-01", "Plan flood relief"))

    assert res["degraded"] is False
    assert mock_exec.call_count == 3
    assert [call.args[0] for call in mock_sleep.call_args_list] == [20, 9]
    retried_steps = [s for s in res["trace"] if s["status"] == "retried"]
    assert len(retried_steps) >= 2
    assert retried_steps[0]["observation"] == "Rate limited, retrying in 20 s"
    assert retried_steps[1]["observation"] == "Rate limited, retrying in 9 s"
    assert [s["step"] for s in res["trace"]] == list(range(1, len(res["trace"]) + 1))


def test_fallback_model_used_once_after_primary_rate_limited():
    class _ResourceExhaustedError(Exception):
        code = 429
        status = "RESOURCE_EXHAUSTED"

    fake_settings = SimpleNamespace(
        is_gemini_configured=True,
        gemini_model="gemini-3-flash-preview",
        gemini_fallback_model="gemini-2.5-flash-lite",
        gemini_thinking_budget=0,
    )
    mock_sleep = AsyncMock()
    success_out = _sample_success_adk_out()

    async def _side_effect(**kwargs):
        if kwargs.get("model_name") == "gemini-3-flash-preview":
            raise _ResourceExhaustedError("429 RESOURCE_EXHAUSTED. Please retry in 3s.")
        return success_out

    mock_exec = AsyncMock(side_effect=_side_effect)

    with (
        patch("app.agents.pipeline.get_settings", return_value=fake_settings),
        patch("app.agents.pipeline._execute_adk_once", mock_exec),
        patch("app.agents.pipeline.asyncio.sleep", mock_sleep),
    ):
        res = asyncio.run(run_agent_pipeline("scn-kestrel-flood-01", "Plan flood relief"))

    assert res["degraded"] is False
    assert mock_exec.call_count == 4  # 3 on primary + 1 on fallback
    assert [c.kwargs["model_name"] for c in mock_exec.call_args_list] == [
        "gemini-3-flash-preview",
        "gemini-3-flash-preview",
        "gemini-3-flash-preview",
        "gemini-2.5-flash-lite",
    ]
    assert any(s["status"] == "retried" and "Rate limited, retrying in 3 s" in s["observation"] for s in res["trace"])


def test_single_run_guard_rejects_concurrent_pipeline_run():
    from app.agents.pipeline import PipelineBusyError

    fake_settings = SimpleNamespace(
        is_gemini_configured=True,
        gemini_model="gemini-3-flash-preview",
        gemini_fallback_model="",
        gemini_thinking_budget=0,
    )
    started = asyncio.Event()
    release = asyncio.Event()

    async def _slow_exec(**_kwargs):
        started.set()
        await release.wait()
        return _sample_success_adk_out()

    async def _run_concurrent():
        first = asyncio.create_task(run_agent_pipeline("scn-kestrel-flood-01", "First run"))
        await started.wait()
        try:
            second_resp = client.post(
                "/api/agent/run",
                json={"scenario_id": "scn-kestrel-flood-01", "goal": "Double click run"},
            )
            assert second_resp.status_code == 409
            assert "already in progress" in second_resp.json()["detail"].lower()
            try:
                await run_agent_pipeline("scn-kestrel-flood-01", "Direct concurrent call")
                assert False, "Expected PipelineBusyError"
            except PipelineBusyError:
                pass
        finally:
            release.set()
        first_res = await first
        assert first_res["degraded"] is False

    with (
        patch("app.agents.pipeline.get_settings", return_value=fake_settings),
        patch("app.agents.pipeline._execute_adk_once", side_effect=_slow_exec),
    ):
        asyncio.run(_run_concurrent())


def test_friendly_quota_message_hides_internal_exception_class_and_ui_updates():
    class _ResourceExhaustedError(Exception):
        code = 429
        status = "RESOURCE_EXHAUSTED"

    fake_settings = SimpleNamespace(
        is_gemini_configured=True,
        gemini_model="gemini-3-flash-preview",
        gemini_fallback_model="gemini-2.5-flash-lite",
        gemini_thinking_budget=0,
    )
    mock_sleep = AsyncMock()
    mock_exec = AsyncMock(side_effect=_ResourceExhaustedError("429 RESOURCE_EXHAUSTED. Please retry in 25s."))

    with (
        patch("app.agents.pipeline.get_settings", return_value=fake_settings),
        patch("app.agents.pipeline._execute_adk_once", mock_exec),
        patch("app.agents.pipeline.asyncio.sleep", mock_sleep),
        patch("app.agents.pipeline.get_weather_context", return_value={"available": False, "error": "offline"}),
        patch("app.agents.pipeline.get_river_discharge", return_value={"available": False, "source": "open-meteo-flood", "fetched_at": "2026-12-18T10:00:00Z", "error": "offline"}),
    ):
        res = asyncio.run(run_agent_pipeline("scn-kestrel-flood-01", "Quota exhaustion test"))

    assert res["degraded"] is True
    assert res["message"] == "AI quota reached. Showing the verified deterministic plan."
    assert "_ResourceExhaustedError" not in res["message"]
    for step in res["trace"]:
        assert "_ResourceExhaustedError" not in (step.get("observation") or "")
        assert "_ResourceExhaustedError" not in (step.get("note") or "")

    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    header_src = (root / "frontend" / "src" / "components" / "Header.jsx").read_text(encoding="utf-8")
    agent_ctl_src = (root / "frontend" / "src" / "pages" / "AgentControl.jsx").read_text(encoding="utf-8")
    assert "Live data" not in header_src
    assert "Load last saved run" not in header_src
    assert "Retry with AI" in agent_ctl_src
    assert "Load last saved run" in agent_ctl_src


def test_lock_released_after_exception_and_unknown_scenario():
    import app.agents.pipeline as pipeline_mod
    from app.engines.scenario_service import ScenarioNotFoundError

    fake_settings = SimpleNamespace(
        is_gemini_configured=True,
        gemini_model="gemini-3-flash-preview",
        gemini_fallback_model="",
        gemini_thinking_budget=0,
    )
    with (
        patch("app.agents.pipeline.get_settings", return_value=fake_settings),
        patch("app.agents.pipeline._execute_adk_once", AsyncMock(return_value=_sample_success_adk_out())),
    ):
        try:
            asyncio.run(run_agent_pipeline("scn-does-not-exist", "Bad scenario"))
            assert False, "Expected ScenarioNotFoundError"
        except ScenarioNotFoundError:
            pass
        assert pipeline_mod._ACTIVE_RUN is None

        with patch("app.agents.pipeline._execute_adk_once", AsyncMock(side_effect=ValueError("Unexpected failure"))):
            try:
                with patch("app.agents.pipeline.build_plan", side_effect=RuntimeError("Fallback failure")):
                    with (
                        patch("app.agents.pipeline.get_weather_context", return_value={"available": False}),
                        patch("app.agents.pipeline.get_river_discharge", return_value={"available": False, "source": "open-meteo-flood", "fetched_at": "2026-12-18T10:00:00Z"}),
                    ):
                        asyncio.run(run_agent_pipeline("scn-kestrel-flood-01", "Crash test"))
                assert False, "Expected RuntimeError"
            except RuntimeError:
                pass
        assert pipeline_mod._ACTIVE_RUN is None

        # Lock is released so next run immediately succeeds
        res = asyncio.run(run_agent_pipeline("scn-kestrel-flood-01", "Recovery run"))
        assert res["status"] == "completed"
        assert pipeline_mod._ACTIVE_RUN is None


def test_lock_auto_expires_after_ttl_and_logs(caplog):
    import logging
    import time
    import app.agents.pipeline as pipeline_mod

    fake_settings = SimpleNamespace(
        is_gemini_configured=True,
        gemini_model="gemini-3-flash-preview",
        gemini_fallback_model="",
        gemini_thinking_budget=0,
    )
    pipeline_mod._ACTIVE_RUN = {
        "run_id": "run-hung-old-01",
        "scenario_id": "scn-kestrel-flood-01",
        "goal": "Hung run",
        "started_at": "2026-12-18T00:00:00+00:00",
        "started_monotonic": time.monotonic() - 200.0,
        "task": None,
    }

    try:
        with (
            caplog.at_level(logging.WARNING, logger="app.agents.pipeline"),
            patch("app.agents.pipeline.PIPELINE_LOCK_TTL_SECONDS", 180),
            patch("app.agents.pipeline.get_settings", return_value=fake_settings),
            patch("app.agents.pipeline._execute_adk_once", AsyncMock(return_value=_sample_success_adk_out())),
        ):
            res = asyncio.run(run_agent_pipeline("scn-kestrel-flood-01", "Post-expiry run"))
        assert res["status"] == "completed"
        assert "expired" in caplog.text.lower()
        assert "run-hung-old-01" in caplog.text
    finally:
        pipeline_mod._ACTIVE_RUN = None


def test_409_payload_and_cancel_endpoint_release_lock():
    import app.agents.pipeline as pipeline_mod

    fake_settings = SimpleNamespace(
        is_gemini_configured=True,
        gemini_model="gemini-3-flash-preview",
        gemini_fallback_model="",
        gemini_thinking_budget=0,
    )
    started = asyncio.Event()
    release = asyncio.Event()

    async def _slow_exec(**_kwargs):
        started.set()
        await release.wait()
        return _sample_success_adk_out()

    async def _flow():
        first = asyncio.create_task(run_agent_pipeline("scn-kestrel-flood-01", "Slow active run"))
        await started.wait()

        # 409 returns active run id & start time
        conflict_resp = client.post(
            "/api/agent/run",
            json={"scenario_id": "scn-kestrel-flood-01", "goal": "Duplicate run"},
        )
        assert conflict_resp.status_code == 409
        body = conflict_resp.json()
        active_id = body["active_run_id"]
        assert active_id.startswith("run-")
        assert body["started_at"]
        assert isinstance(body["elapsed_seconds"], int)
        assert "already in progress" in body["detail"].lower()

        # Polling GET /api/agent/runs/{run_id} & /api/agent/runs reflect active state
        live_run = client.get(f"/api/agent/runs/{active_id}")
        assert live_run.status_code == 200
        assert live_run.json()["status"] == "running"
        assert live_run.json()["started_at"] == body["started_at"]

        runs_summary = client.get("/api/agent/runs")
        assert runs_summary.status_code == 200
        assert runs_summary.json()[0]["id"] == active_id
        assert runs_summary.json()[0]["status"] == "running"

        # Cancel endpoint stops run and immediately releases lock
        cancel_resp = client.post(f"/api/agent/runs/{active_id}/cancel")
        assert cancel_resp.status_code == 200
        assert cancel_resp.json()["status"] == "stopped"
        assert cancel_resp.json()["released"] is True
        assert pipeline_mod._ACTIVE_RUN is None

        stopped_run = client.get(f"/api/agent/runs/{active_id}")
        assert stopped_run.status_code == 200
        assert stopped_run.json()["status"] == "stopped"

        release.set()
        try:
            await first
        except asyncio.CancelledError:
            pass

        # A subsequent run succeeds immediately after cancel
        with patch("app.agents.pipeline._execute_adk_once", AsyncMock(return_value=_sample_success_adk_out())):
            next_res = await run_agent_pipeline("scn-kestrel-flood-01", "Run after cancel")
            assert next_res["status"] == "completed"

    with (
        patch("app.agents.pipeline.get_settings", return_value=fake_settings),
        patch("app.agents.pipeline._execute_adk_once", side_effect=_slow_exec),
    ):
        asyncio.run(_flow())

    missing_cancel = client.post("/api/agent/runs/run-does-not-exist/cancel")
    assert missing_cancel.status_code == 404


def test_hard_overall_timeout_degrades_stops_retrying_and_releases_lock():
    import app.agents.pipeline as pipeline_mod

    fake_settings = SimpleNamespace(
        is_gemini_configured=True,
        gemini_model="gemini-3-flash-preview",
        gemini_fallback_model="gemini-2.5-flash-lite",
        gemini_thinking_budget=0,
    )

    async def _very_slow_exec(**_kwargs):
        await asyncio.sleep(0.4)
        return _sample_success_adk_out()

    mock_exec = AsyncMock(side_effect=_very_slow_exec)

    with (
        patch("app.agents.pipeline.PIPELINE_HARD_TIMEOUT_SECONDS", 0.05),
        patch("app.agents.pipeline.get_settings", return_value=fake_settings),
        patch("app.agents.pipeline._execute_adk_once", mock_exec),
        patch("app.agents.pipeline.get_weather_context", return_value={"available": False, "error": "offline"}),
        patch("app.agents.pipeline.get_river_discharge", return_value={"available": False, "source": "open-meteo-flood", "fetched_at": "2026-12-18T10:00:00Z", "error": "offline"}),
    ):
        res = asyncio.run(run_agent_pipeline("scn-kestrel-flood-01", "Timeout test"))

    assert mock_exec.call_count == 1  # stopped retrying immediately on hard timeout
    assert res["degraded"] is True
    assert res["status"] == "degraded"
    assert "150 seconds" in res["message"]
    assert pipeline_mod._ACTIVE_RUN is None

    # Verify frontend guard UI wiring
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    ctx_src = (root / "frontend" / "src" / "context" / "PlanContext.jsx").read_text(encoding="utf-8")
    ctl_src = (root / "frontend" / "src" / "pages" / "AgentControl.jsx").read_text(encoding="utf-8")
    assert "cancelAgentRun" in ctx_src
    assert "getRun(runId)" in ctx_src
    assert "A run is already in progress (started" in ctl_src
    assert "disabled={isRunActive}" in ctl_src

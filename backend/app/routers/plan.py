from typing import Any, Dict, List
from fastapi import APIRouter, HTTPException

from app.db.run_store import list_saved_plans, persist_approval, persist_plan_run
from app.engines.comparison_engine import compare_plans
from app.engines.plan_builder import build_plan
from app.engines.scenario_service import (
    InvalidWhatIfChangeError,
    ScenarioNotFoundError,
    apply_whatif_changes,
    load_scenario_by_id,
)
from app.schemas import (
    ApproveRequest,
    ApproveResponse,
    PlanRequest,
    PlanResponse,
    WhatIfRequest,
    WhatIfResponse,
)

router = APIRouter(prefix="/api", tags=["planning"])


def _collect_whatif_changes(payload: WhatIfRequest) -> List[Dict[str, Any]]:
    """Combine explicit `changes` list with optional legacy frontend toggle fields."""
    changes: List[Dict[str, Any]] = list(payload.changes or [])
    if payload.closedRoadId:
        changes.append({"type": "close_road", "roadId": payload.closedRoadId})
    if payload.disableW2:
        changes.append({"type": "disable_warehouse", "warehouseId": "W2"})
    if payload.raiseZoneASeverity:
        changes.append(
            {
                "type": "set_severity",
                "zoneId": "A",
                "severity": "Critical",
                "severityScore": 94,
                "waterDepthM": 2.6,
            }
        )
    if payload.waterReductionPct and payload.waterReductionPct > 0:
        changes.append(
            {
                "type": "reduce_inventory_pct",
                "resource": "water",
                "pct": payload.waterReductionPct,
            }
        )
    return changes


@router.post("/plan", response_model=PlanResponse)
def generate_plan(payload: PlanRequest = PlanRequest()) -> PlanResponse:
    """Generate a pure deterministic, verified flood relief plan for a simulated scenario."""
    try:
        scenario = load_scenario_by_id(payload.scenario_id)
    except ScenarioNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    result = build_plan(
        scenario=scenario,
        goal=payload.goal,
        days=payload.days,
        reserve_ratio=payload.reserveRatio,
    )
    persist_plan_run({**result, "aiUsed": False, "fallbackUsed": False}, [])
    return PlanResponse(**result)


@router.post("/whatif", response_model=WhatIfResponse)
def simulate_whatif(payload: WhatIfRequest = WhatIfRequest()) -> WhatIfResponse:
    """Apply What-If disruptions on a copy of a scenario and compare old vs new plan."""
    try:
        scenario = load_scenario_by_id(payload.scenario_id)
        changes = _collect_whatif_changes(payload)
        mutated_scenario, applied_notes = apply_whatif_changes(scenario, changes)
    except ScenarioNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidWhatIfChangeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    old_plan = payload.basePlan or build_plan(
        scenario=scenario,
        plan_id="plan-a-baseline",
        plan_name="Plan A — Baseline Coordinated Response",
    )["plan"]

    new_bundle = build_plan(
        scenario=mutated_scenario,
        plan_id="plan-b-whatif",
        plan_name="Plan B — Contingency Replan",
        goal="Contingency replanning under simulated disruptions",
    )
    comparison = compare_plans(old_plan, new_bundle["plan"], applied_changes=applied_notes)
    persist_plan_run(
        {**new_bundle, "aiUsed": False, "fallbackUsed": False},
        [
            {
                "id": "agent-monitoring-whatif",
                "step": 1,
                "name": "Review & Monitoring (What-If)",
                "role": "Detects disruptions and triggers deterministic contingency replanning.",
                "color": "#6D28D9",
                "iconName": "Activity",
                "triggerMode": "Event-triggered",
                "plan": "Apply disruption mutations and recompute verified contingency plan.",
                "toolCalled": "apply_whatif_changes, build_plan, compare_plans",
                "input": f"changes={len(changes)}",
                "summary": comparison["explanation"],
                "observation": f"diffEntries={len(comparison['diff'])}, verificationPassed={new_bundle['verification']['passed']}",
                "output": {"facts": comparison["facts"], "verification": new_bundle["verification"]},
                "durationMs": 8,
                "status": "done",
                "mode": "deterministic",
            }
        ],
    )

    return WhatIfResponse(
        oldPlan=old_plan,
        newPlan=new_bundle["plan"],
        diff=comparison["diff"],
        facts=comparison["facts"],
        verification=new_bundle["verification"],
        explanation=comparison["explanation"],
    )


@router.post("/approve", response_model=ApproveResponse)
def approve_plan(payload: ApproveRequest) -> ApproveResponse:
    """Record human-in-the-loop approval or change request after verifying plan checks pass."""
    saved = list_saved_plans()
    target = next(
        (p for p in saved["plans"] if p.get("id") == payload.planId or p.get("plan", {}).get("id") == payload.planId),
        None,
    )
    if payload.decision == "Approved" and target is not None:
        verification = (target.get("plan") or {}).get("verification") or {}
        if verification.get("passed") is False:
            raise HTTPException(
                status_code=400,
                detail="Cannot approve dispatch: plan failed mandatory verification checks.",
            )

    res = persist_approval(
        plan_id=payload.planId,
        decision=payload.decision,
        actor_name=payload.reviewer,
        notes=payload.notes,
    )
    return ApproveResponse(**res)


@router.get("/plans")
def get_plans() -> Dict[str, Any]:
    """Return saved plans and approval audit records."""
    return list_saved_plans()

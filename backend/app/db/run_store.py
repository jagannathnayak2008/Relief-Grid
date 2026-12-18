"""Persistence store for plans, agent_runs, approvals (with SHA-256 hash), dispatches, and append-only audit log."""

import hashlib
import json
import logging
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.db.supabase_client import get_supabase_client
from app.engines.scenario_service import load_scenario_by_id

logger = logging.getLogger(__name__)
LOCAL_STORE_PATH = Path(__file__).resolve().parent.parent / "data" / "runtime_store.json"
_IN_MEMORY_AGENT_RUNS: Dict[str, Dict[str, Any]] = {}
_SEEDED_SCENARIOS: set[str] = set()


def _ensure_scenario_in_supabase(client: Any, scenario_id: str) -> None:
    """Ensure `public.scenarios` contains `scenario_id` so FK inserts to `plans`/`agent_runs` succeed."""
    if not scenario_id or scenario_id in _SEEDED_SCENARIOS:
        return
    try:
        scn = load_scenario_by_id(scenario_id)
        client.table("scenarios").upsert(
            {
                "id": scn["id"],
                "title": scn.get("title", scn["id"]),
                "basin_name": scn.get("basinName", "Kestrel River Basin (Simulated)"),
                "simulation_notice": scn.get("simulationNotice", "Illustrative simulation values, not real disaster data"),
                "is_simulated": True,
                "map_center": scn.get("mapCenter", [3.195, 101.69]),
                "map_zoom": int(scn.get("mapZoom", 12)),
            }
        ).execute()
        _SEEDED_SCENARIOS.add(scenario_id)
    except Exception as exc:
        logger.info("Supabase scenario upsert skipped (non-fatal): %s", exc)

RISK_LEVEL_BY_EVENT: Dict[str, str] = {
    "view": "low",
    "export": "low",
    "plan_generated": "low",
    "review_round_passed": "low",
    "replan_requested": "medium",
    "review_round_failed": "medium",
    "run_stopped": "medium",
    "error": "medium",
    "approval_granted": "high",
    "approval_rejected": "high",
    "changes_requested": "high",
    "approval_revoked": "high",
    "dispatch_simulated": "high",
}


class ApprovalPolicyError(ValueError):
    """Raised when an approval, revocation, or dispatch action violates safety policy."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def sanitize_plain_text(value: str, max_len: int = 500) -> str:
    """Strip HTML angle brackets and trim whitespace so text is stored strictly as plain text."""
    cleaned = re.sub(r"[<>]", "", str(value or "")).strip()
    return cleaned[:max_len]


def compute_plan_hash(plan_obj: Dict[str, Any]) -> str:
    """Compute canonical SHA-256 hex digest of a plan's operational data (zones, metrics, inaccessibleZones)."""
    canonical_payload = {
        "scenarioId": plan_obj.get("scenarioId"),
        "zones": plan_obj.get("zones") or [],
        "metrics": plan_obj.get("metrics") or {},
        "inaccessibleZones": plan_obj.get("inaccessibleZones") or [],
    }
    encoded = json.dumps(canonical_payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _load_local_store() -> Dict[str, Any]:
    default = {"plans": [], "agent_runs": [], "approvals": [], "audit_events": [], "dispatches": []}
    if not LOCAL_STORE_PATH.exists():
        return default
    try:
        with LOCAL_STORE_PATH.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
            return {
                "plans": list(data.get("plans", [])),
                "agent_runs": list(data.get("agent_runs", [])),
                "approvals": list(data.get("approvals", [])),
                "audit_events": list(data.get("audit_events", [])),
                "dispatches": list(data.get("dispatches", [])),
            }
    except Exception as exc:
        logger.warning("Failed to read local runtime store: %s", exc)
        return default


def _save_local_store(store: Dict[str, Any]) -> None:
    try:
        LOCAL_STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOCAL_STORE_PATH.open("w", encoding="utf-8") as fh:
            json.dump(store, fh, indent=2)
    except Exception as exc:
        logger.warning("Failed to persist local runtime store: %s", exc)


def append_audit_event(
    event_type: str,
    actor: str,
    detail: str,
    run_id: Optional[str] = None,
    risk_level: Optional[str] = None,
) -> Dict[str, Any]:
    """Append an immutable audit event with risk level, timestamp, actor, and detail."""
    resolved_risk = risk_level or RISK_LEVEL_BY_EVENT.get(event_type, "medium")
    if resolved_risk not in ("low", "medium", "high"):
        resolved_risk = "medium"

    now_iso = datetime.now(timezone.utc).isoformat()
    event = {
        "id": f"aud-{uuid.uuid4().hex[:10]}",
        "run_id": run_id,
        "event_type": event_type,
        "timestamp": now_iso,
        "actor": sanitize_plain_text(actor, 120) or "system",
        "risk_level": resolved_risk,
        "detail": sanitize_plain_text(detail, 500),
    }

    try:
        client = get_supabase_client()
        if client is not None:
            client.table("audit_events").insert(
                {
                    "run_id": run_id,
                    "event_type": event_type,
                    "actor": event["actor"],
                    "risk_level": resolved_risk,
                    "detail": event["detail"],
                    "created_at": now_iso,
                }
            ).execute()
    except Exception as exc:
        logger.info("Supabase audit_events insert skipped (non-fatal): %s", exc)

    store = _load_local_store()
    store["audit_events"].append(event)  # append-only chronological order
    store["audit_events"] = store["audit_events"][-500:]
    _save_local_store(store)
    return event


def list_audit_events(
    run_id: Optional[str] = None,
    risk_level: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """List append-only audit events from Supabase (when configured) or local fallback store."""
    events: List[Dict[str, Any]] = []
    client = get_supabase_client()
    if client is not None:
        try:
            q = client.table("audit_events").select("*").order("created_at", desc=False).limit(500)
            if run_id:
                q = q.eq("run_id", run_id)
            if risk_level and risk_level != "all":
                q = q.eq("risk_level", risk_level)
            rows = q.execute().data or []
            for row in rows:
                events.append(
                    {
                        "id": str(row.get("id")),
                        "run_id": row.get("run_id"),
                        "event_type": row.get("event_type"),
                        "timestamp": row.get("created_at"),
                        "actor": row.get("actor"),
                        "risk_level": row.get("risk_level"),
                        "detail": row.get("detail", ""),
                    }
                )
            if events:
                return events
        except Exception as exc:
            logger.info("Supabase audit_events read fallback to local store: %s", exc)

    store = _load_local_store()
    events = list(store.get("audit_events", []))
    if run_id:
        events = [e for e in events if e.get("run_id") == run_id]
    if risk_level and risk_level != "all":
        events = [e for e in events if e.get("risk_level") == risk_level]
    return events


def persist_plan_run(
    plan_bundle: Dict[str, Any],
    trace: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Persist a Stage 2 plan and optional trace (Supabase first, local JSON fallback)."""
    plan = plan_bundle["plan"]
    plan_id = plan["id"]
    now_iso = datetime.now(timezone.utc).isoformat()
    storage_backend = "local_json"

    record = {
        "id": plan_id,
        "createdAt": plan.get("generatedAt", now_iso),
        "scenario": plan.get("name", plan.get("scenarioId")),
        "scenarioId": plan.get("scenarioId"),
        "goal": plan.get("goal", ""),
        "status": plan.get("status", "Draft"),
        "reviewer": "Pending Commander Review",
        "aiUsed": bool(plan_bundle.get("aiUsed", False)),
        "fallbackUsed": bool(plan_bundle.get("fallbackUsed", False)),
        "plan": plan,
        "trace": trace,
    }

    client = get_supabase_client()
    if client is not None:
        try:
            _ensure_scenario_in_supabase(client, plan["scenarioId"])
            db_plan_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, plan_id))
            metrics = plan.get("metrics") or {}
            client.table("plans").upsert(
                {
                    "id": db_plan_id,
                    "scenario_id": plan["scenarioId"],
                    "name": plan["name"],
                    "total_water_allocated": int(metrics.get("totalAllocatedWater", 0)),
                    "total_food_allocated": int(metrics.get("totalAllocatedFood", 0)),
                    "total_medical_allocated": int(metrics.get("totalAllocatedMedical", 0)),
                    "total_unmet_demand": int(metrics.get("totalWaterShortage", 0)),
                    "metrics": metrics,
                    "fairness_summary": plan.get("fairness", {}),
                    "verification_summary": plan.get("verification", {}),
                    "ai_used": bool(plan_bundle.get("aiUsed", False)),
                    "fallback_used": bool(plan_bundle.get("fallbackUsed", False)),
                }
            ).execute()
            storage_backend = "supabase+local_json"
        except Exception as exc:
            logger.info("Supabase plan upsert skipped/fallback to local JSON: %s", exc)

    store = _load_local_store()
    store["plans"] = [record] + [p for p in store["plans"] if p.get("id") != plan_id]
    store["plans"] = store["plans"][:30]
    _save_local_store(store)
    return {"storage": storage_backend, "planId": plan_id}


def persist_approval(
    plan_id: str,
    decision: str,
    actor_name: str = "Authorised Human Operator (Simulated)",
    notes: str = "",
) -> Dict[str, Any]:
    """Legacy Stage 2/3 plan approval helper."""
    now_iso = datetime.now(timezone.utc).isoformat()
    approval_id = f"apr-{uuid.uuid4().hex[:8]}"
    normalized = "Approved" if decision == "Approved" else ("Rejected" if decision == "Rejected" else "Changes Requested")

    store = _load_local_store()
    entry = {
        "id": approval_id,
        "planId": plan_id,
        "decision": normalized,
        "reviewer": sanitize_plain_text(actor_name, 100),
        "notes": sanitize_plain_text(notes, 500),
        "approvedAt": now_iso,
        "risk_level": "high",
    }
    store["approvals"].insert(0, entry)
    store["approvals"] = store["approvals"][:50]
    for p in store["plans"]:
        if p.get("id") == plan_id or p.get("plan", {}).get("id") == plan_id:
            p["status"] = normalized
            p["reviewer"] = entry["reviewer"]
            if isinstance(p.get("plan"), dict):
                p["plan"]["status"] = normalized
    _save_local_store(store)
    return {
        "ok": True,
        "approvalId": approval_id,
        "planId": plan_id,
        "status": normalized,
        "approvedAt": now_iso,
        "reviewer": entry["reviewer"],
        "notes": entry["notes"],
    }


def list_saved_plans() -> Dict[str, Any]:
    """Return saved plans and approval audit records."""
    store = _load_local_store()
    return {
        "plans": store["plans"],
        "approvals": store["approvals"],
    }


def save_agent_run(run_result: Dict[str, Any], scenario_id: str) -> None:
    """Persist an `/api/agent/run` execution cleanly; never raise on storage error."""
    run_id = str(run_result.get("run_id", ""))
    if not run_id:
        return

    _IN_MEMORY_AGENT_RUNS[run_id] = run_result

    try:
        client = get_supabase_client()
        if client is not None:
            _ensure_scenario_in_supabase(client, scenario_id)
            plan_obj = run_result.get("plan") or {}
            metrics = plan_obj.get("metrics") or {}
            db_plan_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, str(plan_obj.get("id") or run_id)))

            client.table("plans").upsert(
                {
                    "id": db_plan_id,
                    "scenario_id": scenario_id,
                    "name": plan_obj.get("name", f"Plan {run_id}"),
                    "total_water_allocated": int(metrics.get("totalAllocatedWater", 0)),
                    "total_food_allocated": int(metrics.get("totalAllocatedFood", 0)),
                    "total_medical_allocated": int(metrics.get("totalAllocatedMedical", 0)),
                    "total_unmet_demand": int(metrics.get("totalWaterShortage", 0)),
                    "metrics": metrics,
                    "fairness_summary": plan_obj.get("fairness", {}),
                    "verification_summary": plan_obj.get("verification", {}),
                    "ai_used": bool(plan_obj.get("aiUsed", False)),
                    "fallback_used": bool(run_result.get("degraded", False)),
                }
            ).execute()

            client.table("decision_reports").insert(
                {
                    "plan_id": db_plan_id,
                    "scenario_id": scenario_id,
                    "title": run_id,
                    "report_payload": run_result,
                }
            ).execute()

            trace_rows = []
            for step in run_result.get("trace") or []:
                raw_status = str(step.get("status", "done"))
                db_status = (
                    "failed"
                    if raw_status == "failed"
                    else ("fallback" if run_result.get("degraded") else "completed")
                )
                trace_rows.append(
                    {
                        "plan_id": db_plan_id,
                        "scenario_id": scenario_id,
                        "agent_name": str(step.get("agent", "agent")),
                        "stage_order": int(step.get("step", 1)),
                        "status": db_status,
                        "tool_calls": [
                            {
                                "tool": step.get("tool"),
                                "arguments": step.get("arguments", {}),
                            }
                        ],
                        "structured_output": {
                            "run_id": run_id,
                            "observation": step.get("observation", ""),
                            "note": step.get("note", ""),
                            "review_round": step.get("review_round"),
                        },
                        "duration_ms": int(step.get("duration_ms", 0)),
                        "error_message": run_result.get("message") if run_result.get("degraded") else None,
                    }
                )
            if trace_rows:
                client.table("agent_runs").insert(trace_rows).execute()
    except Exception as exc:
        logger.warning("Supabase agent_runs insert failed (non-fatal): %s", exc)

    try:
        store = _load_local_store()
        existing = [r for r in store["agent_runs"] if r.get("run_id") != run_id]
        store["agent_runs"] = [run_result] + existing
        store["agent_runs"] = store["agent_runs"][:30]
        _save_local_store(store)
    except Exception as exc:
        logger.warning("Local agent_runs save failed (non-fatal): %s", exc)


def get_agent_run_by_id(run_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve a saved agent run from memory, local JSON store, or Supabase."""
    if run_id in _IN_MEMORY_AGENT_RUNS:
        return _IN_MEMORY_AGENT_RUNS[run_id]
    store = _load_local_store()
    for item in store["agent_runs"]:
        if item.get("run_id") == run_id:
            return item

    client = get_supabase_client()
    if client is not None:
        try:
            rows = (
                client.table("decision_reports")
                .select("report_payload")
                .eq("title", run_id)
                .limit(1)
                .execute()
                .data
                or []
            )
            if rows and isinstance(rows[0].get("report_payload"), dict):
                payload = rows[0]["report_payload"]
                _IN_MEMORY_AGENT_RUNS[run_id] = payload
                return payload
        except Exception as exc:
            logger.info("Supabase run read-back failed (non-fatal): %s", exc)
    return None


def update_agent_run_record(run_id: str, updated: Dict[str, Any]) -> None:
    """Update a saved agent run record cleanly (e.g. when simulating plan mutation test or status)."""
    _IN_MEMORY_AGENT_RUNS[run_id] = updated
    store = _load_local_store()
    store["agent_runs"] = [
        updated if r.get("run_id") == run_id else r
        for r in store["agent_runs"]
    ]
    _save_local_store(store)


def list_agent_runs(limit: int = 20) -> List[Dict[str, Any]]:
    """Return summaries of the latest persisted `/api/agent/run` executions (local + Supabase)."""
    seen: Dict[str, Dict[str, Any]] = {}
    store = _load_local_store()
    candidates = list(_IN_MEMORY_AGENT_RUNS.values()) + list(store.get("agent_runs", []))

    supa_approvals_by_run: Dict[str, Dict[str, Any]] = {}
    supa_dispatches_by_run: Dict[str, Dict[str, Any]] = {}

    client = get_supabase_client()
    if client is not None:
        try:
            rows = (
                client.table("decision_reports")
                .select("report_payload")
                .order("created_at", desc=True)
                .limit(limit)
                .execute()
                .data
                or []
            )
            for row in rows:
                payload = row.get("report_payload")
                if isinstance(payload, dict) and payload.get("run_id"):
                    _IN_MEMORY_AGENT_RUNS.setdefault(payload["run_id"], payload)
                    candidates.append(payload)

            # Batch-fetch approvals and dispatches (2 queries instead of 2*N sequential calls)
            a_rows = (
                client.table("approvals")
                .select("*")
                .order("decided_at", desc=True)
                .limit(200)
                .execute()
                .data
                or []
            )
            for r in a_rows:
                rid = r.get("run_id")
                if rid and rid not in supa_approvals_by_run:
                    supa_approvals_by_run[rid] = {
                        "decision": r.get("decision"),
                    }

            d_rows = (
                client.table("simulated_dispatches")
                .select("run_id, dispatched_at")
                .order("dispatched_at", desc=True)
                .limit(200)
                .execute()
                .data
                or []
            )
            for d in d_rows:
                rid = d.get("run_id")
                if rid and rid not in supa_dispatches_by_run:
                    supa_dispatches_by_run[rid] = d
        except Exception as exc:
            logger.info("Supabase runs list read-back skipped (non-fatal): %s", exc)

    local_approvals_by_run: Dict[str, Dict[str, Any]] = {}
    for a in store.get("approvals", []):
        rid = a.get("run_id")
        if rid and rid not in local_approvals_by_run:
            local_approvals_by_run[rid] = a
    local_dispatches_by_run = {d.get("run_id"): d for d in store.get("dispatches", []) if d.get("run_id")}

    for item in candidates:
        rid = item.get("run_id")
        if not rid or rid in seen:
            continue
        plan = item.get("plan") or {}
        ver = item.get("verification") or {}
        latest_approval = local_approvals_by_run.get(rid) or supa_approvals_by_run.get(rid)
        has_dispatch = rid in local_dispatches_by_run or rid in supa_dispatches_by_run
        seen[rid] = {
            "id": rid,
            "goal": str(plan.get("goal") or ""),
            "scenario": str(plan.get("scenarioId") or ""),
            "status": str(item.get("status") or "completed"),
            "created_at": str(plan.get("generatedAt") or datetime.now(timezone.utc).isoformat()),
            "degraded": bool(item.get("degraded", False)),
            "verification_passed": bool(ver.get("passed", False)),
            "approval_status": (latest_approval or {}).get("decision") or "pending",
            "dispatched": bool(has_dispatch),
        }

    summaries = sorted(seen.values(), key=lambda x: x["created_at"], reverse=True)
    return summaries[: max(1, min(50, limit))]


def get_run_approval_state(run_id: str, store: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Return latest approval record and dispatch status for a run (local + Supabase)."""
    data = store if store is not None else _load_local_store()
    run_approvals = [a for a in data.get("approvals", []) if a.get("run_id") == run_id]
    latest = run_approvals[0] if run_approvals else None
    dispatch = next((d for d in data.get("dispatches", []) if d.get("run_id") == run_id), None)

    if latest is None or dispatch is None:
        client = get_supabase_client()
        if client is not None:
            try:
                if latest is None:
                    a_rows = (
                        client.table("approvals")
                        .select("*")
                        .eq("run_id", run_id)
                        .order("decided_at", desc=True)
                        .limit(1)
                        .execute()
                        .data
                        or []
                    )
                    if a_rows:
                        r = a_rows[0]
                        latest = {
                            "id": str(r.get("id")),
                            "run_id": r.get("run_id"),
                            "plan_id": r.get("plan_id"),
                            "decision": r.get("decision"),
                            "approver_name": r.get("actor_name"),
                            "note": r.get("notes", ""),
                            "plan_hash": r.get("plan_hash"),
                            "risk_level": r.get("risk_level", "high"),
                            "decided_at": r.get("decided_at"),
                            "revoked": bool(r.get("revoked", False)),
                        }
                if dispatch is None:
                    d_rows = (
                        client.table("simulated_dispatches")
                        .select("*")
                        .eq("run_id", run_id)
                        .order("dispatched_at", desc=True)
                        .limit(1)
                        .execute()
                        .data
                        or []
                    )
                    if d_rows:
                        d = d_rows[0]
                        dispatch = {
                            "run_id": d.get("run_id"),
                            "plan_hash": d.get("plan_hash"),
                            "approved_by": d.get("approved_by"),
                            "approved_at": d.get("approved_at"),
                            "dispatched_at": d.get("dispatched_at"),
                            "orders": d.get("orders") or [],
                            "status": "simulated",
                            "notice": "High-risk action completed in SIMULATION ONLY. No real-world dispatch occurred.",
                        }
            except Exception as exc:
                logger.info("Supabase approval state read-back skipped (non-fatal): %s", exc)

    return {
        "run_id": run_id,
        "latest_decision": latest.get("decision") if latest else None,
        "latest_approval": latest,
        "dispatched": dispatch is not None,
        "dispatch_record": dispatch,
    }


def list_all_run_approvals() -> List[Dict[str, Any]]:
    """Return chronological list of Stage 5 run approval records (newest first)."""
    client = get_supabase_client()
    if client is not None:
        try:
            rows = (
                client.table("approvals")
                .select("*")
                .not_.is_("run_id", "null")
                .order("decided_at", desc=True)
                .limit(100)
                .execute()
                .data
                or []
            )
            if rows:
                return [
                    {
                        "id": str(r.get("id")),
                        "run_id": r.get("run_id"),
                        "plan_id": r.get("plan_id"),
                        "decision": r.get("decision"),
                        "approver_name": r.get("actor_name"),
                        "note": r.get("notes", ""),
                        "plan_hash": r.get("plan_hash"),
                        "risk_level": r.get("risk_level", "high"),
                        "decided_at": r.get("decided_at"),
                        "revoked": bool(r.get("revoked", False)),
                    }
                    for r in rows
                ]
        except Exception as exc:
            logger.info("Supabase approvals read-back fallback to local store: %s", exc)

    store = _load_local_store()
    return [a for a in store.get("approvals", []) if a.get("run_id")]


def record_run_approval(
    run_id: str,
    decision: str,
    approver_name: str,
    note: str = "",
) -> Dict[str, Any]:
    """Validate and record approve / reject / request_changes for a run with SHA-256 plan_hash."""
    run_obj = get_agent_run_by_id(run_id)
    if run_obj is None:
        raise ApprovalPolicyError(f"Agent run '{run_id}' not found.", status_code=404)

    clean_approver = sanitize_plain_text(approver_name, 100)
    if not clean_approver:
        raise ApprovalPolicyError("approver_name is required and cannot be blank.", status_code=400)
    clean_note = sanitize_plain_text(note, 500)

    verification = run_obj.get("verification") or {}
    if decision == "approve" and not bool(verification.get("passed", False)):
        raise ApprovalPolicyError(
            "Approval refused: plan verification checks did not pass.",
            status_code=400,
        )

    plan_obj = run_obj.get("plan") or {}
    plan_hash = compute_plan_hash(plan_obj)
    now_iso = datetime.now(timezone.utc).isoformat()
    approval_id = f"apr-{uuid.uuid4().hex[:10]}"

    record = {
        "id": approval_id,
        "run_id": run_id,
        "plan_id": plan_obj.get("id"),
        "decision": decision,
        "approver_name": clean_approver,
        "note": clean_note,
        "plan_hash": plan_hash,
        "risk_level": "high",
        "decided_at": now_iso,
        "revoked": False,
    }

    try:
        client = get_supabase_client()
        if client is not None and plan_obj.get("id"):
            db_plan_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, str(plan_obj["id"])))
            client.table("approvals").insert(
                {
                    "plan_id": db_plan_id,
                    "run_id": run_id,
                    "decision": decision,
                    "actor_name": clean_approver,
                    "notes": clean_note,
                    "plan_hash": plan_hash,
                    "risk_level": "high",
                    "decided_at": now_iso,
                }
            ).execute()
    except Exception as exc:
        logger.info("Supabase approval insert skipped (non-fatal): %s", exc)

    store = _load_local_store()
    store["approvals"].insert(0, record)
    store["approvals"] = store["approvals"][:100]
    _save_local_store(store)

    event_map = {
        "approve": "approval_granted",
        "reject": "approval_rejected",
        "request_changes": "changes_requested",
    }
    append_audit_event(
        event_type=event_map[decision],
        actor=clean_approver,
        detail=f"Decision '{decision}' on run {run_id} (hash {plan_hash[:12]}). Note: {clean_note or 'none'}",
        run_id=run_id,
        risk_level="high",
    )
    return record


def revoke_run_approval(run_id: str, actor_name: str = "Authorised Operator", note: str = "") -> Dict[str, Any]:
    """Revoke an active approval before simulated dispatch."""
    run_obj = get_agent_run_by_id(run_id)
    if run_obj is None:
        raise ApprovalPolicyError(f"Agent run '{run_id}' not found.", status_code=404)

    state = get_run_approval_state(run_id)
    if state["dispatched"]:
        raise ApprovalPolicyError("Cannot revoke approval after dispatch has been simulated.", status_code=400)
    if state["latest_decision"] != "approve":
        raise ApprovalPolicyError("No active approval to revoke for this run.", status_code=400)

    clean_actor = sanitize_plain_text(actor_name, 100) or "Authorised Operator"
    clean_note = sanitize_plain_text(note, 500)
    now_iso = datetime.now(timezone.utc).isoformat()

    revoked_record = {
        "id": f"apr-{uuid.uuid4().hex[:10]}",
        "run_id": run_id,
        "plan_id": (run_obj.get("plan") or {}).get("id"),
        "decision": "Revoked",
        "approver_name": clean_actor,
        "note": clean_note or "Approval revoked before dispatch",
        "plan_hash": state["latest_approval"].get("plan_hash"),
        "risk_level": "high",
        "decided_at": now_iso,
        "revoked": True,
    }

    try:
        client = get_supabase_client()
        plan_id_val = (run_obj.get("plan") or {}).get("id")
        if client is not None and plan_id_val:
            db_plan_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, str(plan_id_val)))
            client.table("approvals").insert(
                {
                    "plan_id": db_plan_id,
                    "run_id": run_id,
                    "decision": "Revoked",
                    "actor_name": clean_actor,
                    "notes": revoked_record["note"],
                    "plan_hash": revoked_record["plan_hash"],
                    "risk_level": "high",
                    "revoked": True,
                    "revoked_at": now_iso,
                    "decided_at": now_iso,
                }
            ).execute()
    except Exception as exc:
        logger.info("Supabase revoke insert skipped (non-fatal): %s", exc)

    store = _load_local_store()
    store["approvals"].insert(0, revoked_record)
    _save_local_store(store)

    append_audit_event(
        event_type="approval_revoked",
        actor=clean_actor,
        detail=f"Approval revoked before dispatch on run {run_id}. {clean_note}".strip(),
        run_id=run_id,
        risk_level="high",
    )
    return revoked_record


def simulate_run_dispatch(run_id: str) -> Dict[str, Any]:
    """Create SIMULATED dispatch orders only when approved, verified, hash-matched, and not already dispatched."""
    run_obj = get_agent_run_by_id(run_id)
    if run_obj is None:
        raise ApprovalPolicyError(f"Agent run '{run_id}' not found.", status_code=404)

    state = get_run_approval_state(run_id)
    if state["dispatched"]:
        raise ApprovalPolicyError("Dispatch already simulated for this run; double dispatch is refused.", status_code=409)
    if state["latest_decision"] != "approve":
        raise ApprovalPolicyError("Dispatch refused: active human approval is required.", status_code=400)

    verification = run_obj.get("verification") or {}
    if not bool(verification.get("passed", False)):
        raise ApprovalPolicyError("Dispatch refused: plan verification did not pass.", status_code=400)

    plan_obj = run_obj.get("plan") or {}
    current_hash = compute_plan_hash(plan_obj)
    approved_hash = (state["latest_approval"] or {}).get("plan_hash")
    if not approved_hash or current_hash != approved_hash:
        raise ApprovalPolicyError(
            "Dispatch refused: plan hash mismatch (plan changed after approval; re-approval required).",
            status_code=409,
        )

    orders: List[Dict[str, Any]] = []
    for z in plan_obj.get("zones") or []:
        if not z.get("routeOpen", False):
            continue
        alloc = z.get("allocated") or {}
        src_map = z.get("sourceByResource") or {}
        for res in ("water", "food", "medical"):
            qty = int(alloc.get(res, 0) or 0)
            if qty <= 0:
                continue
            orders.append(
                {
                    "order_id": f"sim-{uuid.uuid4().hex[:8]}",
                    "zone_id": z.get("id"),
                    "zone_name": z.get("name"),
                    "resource": res,
                    "quantity": qty,
                    "warehouse": src_map.get(res) or z.get("warehouse"),
                    "route": z.get("route"),
                    "eta_minutes": z.get("etaMinutes"),
                    "status": "simulated",
                }
            )

    now_iso = datetime.now(timezone.utc).isoformat()
    approved_by = (state["latest_approval"] or {}).get("approver_name", "Authorised Operator")
    approved_at = (state["latest_approval"] or {}).get("decided_at", now_iso)

    dispatch_record = {
        "run_id": run_id,
        "plan_hash": current_hash,
        "approved_by": approved_by,
        "approved_at": approved_at,
        "dispatched_at": now_iso,
        "orders": orders,
        "status": "simulated",
        "notice": "High-risk action completed in SIMULATION ONLY. No real-world dispatch occurred.",
    }

    try:
        client = get_supabase_client()
        if client is not None:
            client.table("simulated_dispatches").insert(
                {
                    "run_id": run_id,
                    "plan_hash": current_hash,
                    "orders": orders,
                    "approved_by": approved_by,
                    "approved_at": approved_at,
                    "dispatched_at": now_iso,
                }
            ).execute()
    except Exception as exc:
        logger.info("Supabase simulated_dispatches insert skipped (non-fatal): %s", exc)

    store = _load_local_store()
    store["dispatches"].insert(0, dispatch_record)
    _save_local_store(store)

    append_audit_event(
        event_type="dispatch_simulated",
        actor=approved_by,
        detail=f"Created {len(orders)} simulated dispatch order(s) for run {run_id} (hash {current_hash[:12]}).",
        run_id=run_id,
        risk_level="high",
    )
    return dispatch_record

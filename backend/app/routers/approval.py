from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException, Query

from app.db.run_store import (
    ApprovalPolicyError,
    append_audit_event,
    get_agent_run_by_id,
    get_run_approval_state,
    list_all_run_approvals,
    list_audit_events,
    record_run_approval,
    revoke_run_approval,
    simulate_run_dispatch,
)
from app.schemas import AuditExportRequest, RevokeApprovalRequest, RunApprovalRequest

router = APIRouter(prefix="/api", tags=["approval-audit"])


@router.post("/runs/{run_id}/approval")
def approve_or_review_run(run_id: str, payload: RunApprovalRequest) -> Dict[str, Any]:
    """Record high-risk human approval, rejection, or change request with SHA-256 plan_hash."""
    try:
        record = record_run_approval(
            run_id=run_id,
            decision=payload.decision,
            approver_name=payload.approver_name,
            note=payload.note,
        )
        return {
            "approval": record,
            "approval_state": get_run_approval_state(run_id),
        }
    except ApprovalPolicyError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/runs/{run_id}/revoke-approval")
def revoke_approval_endpoint(
    run_id: str,
    payload: RevokeApprovalRequest = RevokeApprovalRequest(),
) -> Dict[str, Any]:
    """Revoke an active approval prior to simulated dispatch."""
    try:
        revoked = revoke_run_approval(
            run_id=run_id,
            actor_name=payload.approver_name,
            note=payload.note,
        )
        return {
            "revoked": revoked,
            "approval_state": get_run_approval_state(run_id),
        }
    except ApprovalPolicyError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/runs/{run_id}/dispatch")
def dispatch_run_simulated(run_id: str) -> Dict[str, Any]:
    """Create SIMULATED dispatch orders if approved, verified, hash-matched, and not yet dispatched."""
    try:
        dispatch = simulate_run_dispatch(run_id)
        return {
            **dispatch,
            "approval_state": get_run_approval_state(run_id),
        }
    except ApprovalPolicyError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/runs/{run_id}/audit-export")
def log_report_export(run_id: str, payload: AuditExportRequest = AuditExportRequest()) -> Dict[str, Any]:
    """Append a low-risk export audit event when downloading a situation report."""
    if get_agent_run_by_id(run_id) is None:
        raise HTTPException(status_code=404, detail=f"Agent run '{run_id}' not found.")
    event = append_audit_event(
        event_type="export",
        actor=payload.actor,
        detail=f"Exported {payload.format} situation report for run {run_id}.",
        run_id=run_id,
        risk_level="low",
    )
    return {"ok": True, "event": event}


@router.get("/approvals")
def get_all_approvals() -> List[Dict[str, Any]]:
    """Return recorded Stage 5 human approval decisions."""
    return list_all_run_approvals()


@router.get("/audit")
def get_audit_log(
    risk_level: Optional[str] = Query(default=None, description="Filter by low, medium, high, or all"),
    run_id: Optional[str] = Query(default=None, description="Filter by run_id"),
) -> List[Dict[str, Any]]:
    """Return append-only audit events filtered optionally by risk_level or run_id."""
    return list_audit_events(run_id=run_id, risk_level=risk_level)


@router.get("/runs/{run_id}/audit")
def get_run_audit_log(run_id: str) -> List[Dict[str, Any]]:
    """Return append-only audit events for a specific run."""
    if get_agent_run_by_id(run_id) is None:
        raise HTTPException(status_code=404, detail=f"Agent run '{run_id}' not found.")
    return list_audit_events(run_id=run_id)

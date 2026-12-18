from typing import Any, Dict, List
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from app.agents.pipeline import (
    PipelineBusyError,
    cancel_agent_run,
    fetch_saved_agent_run,
    get_active_run_summary,
    run_agent_pipeline,
)
from app.db.run_store import list_agent_runs
from app.engines.scenario_service import InvalidWhatIfChangeError, ScenarioNotFoundError
from app.schemas import AgentRunRequest, AgentRunResponse, AgentRunSummary

router = APIRouter(prefix="/api/agent", tags=["agents"])


@router.post("/run", response_model=AgentRunResponse)
async def run_agents(payload: AgentRunRequest = AgentRunRequest()) -> Any:
    """Execute the Google ADK multi-agent pipeline (or agent replanning) and return real trace + plan."""
    try:
        result = await run_agent_pipeline(
            scenario_id=payload.scenario_id,
            goal=payload.goal,
            changes=payload.changes,
            baseline_run_id=payload.baseline_run_id,
        )
    except PipelineBusyError as exc:
        return JSONResponse(
            status_code=409,
            content={
                "detail": str(exc),
                "message": str(exc),
                "active_run_id": exc.active_run_id,
                "run_id": exc.active_run_id,
                "started_at": exc.started_at,
                "elapsed_seconds": exc.elapsed_seconds,
            },
        )
    except ScenarioNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidWhatIfChangeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return AgentRunResponse(**result)


@router.get("/runs", response_model=List[AgentRunSummary])
def get_agent_runs() -> List[AgentRunSummary]:
    """Return any live running execution plus the latest 20 persisted agent runs."""
    persisted = [AgentRunSummary(**item) for item in list_agent_runs(limit=20)]
    active = get_active_run_summary()
    if active:
        active_summary = AgentRunSummary(**active)
        return [active_summary, *[r for r in persisted if r.id != active_summary.id]]
    return persisted


@router.get("/runs/{run_id}", response_model=AgentRunResponse)
def get_agent_run(run_id: str) -> AgentRunResponse:
    """Retrieve a live active run, stopped run, or previously executed agent run by run_id."""
    saved = fetch_saved_agent_run(run_id)
    if saved is None:
        raise HTTPException(status_code=404, detail=f"Agent run '{run_id}' not found.")
    return AgentRunResponse(**saved)


@router.post("/runs/{run_id}/cancel")
def cancel_run(run_id: str) -> Dict[str, Any]:
    """Stop an active agent run and immediately release the server pipeline lock."""
    try:
        return cancel_agent_run(run_id)
    except ScenarioNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

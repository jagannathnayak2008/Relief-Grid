from typing import List
from fastapi import APIRouter, HTTPException

from app.agents.pipeline import PipelineBusyError, fetch_saved_agent_run, run_agent_pipeline
from app.db.run_store import list_agent_runs
from app.engines.scenario_service import InvalidWhatIfChangeError, ScenarioNotFoundError
from app.schemas import AgentRunRequest, AgentRunResponse, AgentRunSummary

router = APIRouter(prefix="/api/agent", tags=["agents"])


@router.post("/run", response_model=AgentRunResponse)
async def run_agents(payload: AgentRunRequest = AgentRunRequest()) -> AgentRunResponse:
    """Execute the Google ADK multi-agent pipeline (or agent replanning) and return real trace + plan."""
    try:
        result = await run_agent_pipeline(
            scenario_id=payload.scenario_id,
            goal=payload.goal,
            changes=payload.changes,
            baseline_run_id=payload.baseline_run_id,
        )
    except PipelineBusyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ScenarioNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidWhatIfChangeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return AgentRunResponse(**result)


@router.get("/runs", response_model=List[AgentRunSummary])
def get_agent_runs() -> List[AgentRunSummary]:
    """Return the latest 20 persisted agent runs."""
    return [AgentRunSummary(**item) for item in list_agent_runs(limit=20)]


@router.get("/runs/{run_id}", response_model=AgentRunResponse)
def get_agent_run(run_id: str) -> AgentRunResponse:
    """Retrieve a previously executed agent run by run_id."""
    saved = fetch_saved_agent_run(run_id)
    if saved is None:
        raise HTTPException(status_code=404, detail=f"Agent run '{run_id}' not found.")
    return AgentRunResponse(**saved)

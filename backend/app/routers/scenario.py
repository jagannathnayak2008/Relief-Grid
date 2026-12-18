import json
from pathlib import Path
from typing import Optional, Tuple
from fastapi import APIRouter, HTTPException, Query
from app.schemas import ScenarioResponse, ScenarioSummary

router = APIRouter(prefix="/api", tags=["scenario"])

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "flood_scenario.json"


def load_scenario_bundle() -> dict:
    if not DATA_PATH.exists():
        raise HTTPException(
            status_code=500,
            detail="Simulated flood_scenario.json dataset is missing.",
        )
    with DATA_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def resolve_scenario(scenario_id: Optional[str] = None) -> Tuple[dict, str, list]:
    """Load and return `(selected_scenario, simulation_notice, available_summaries)`."""
    bundle = load_scenario_bundle()
    scenarios = bundle.get("scenarios", [])
    if not scenarios:
        raise HTTPException(status_code=404, detail="No scenarios found in dataset.")

    available = [
        ScenarioSummary(
            id=item["id"],
            title=item["title"],
            basinName=item["basinName"],
        )
        for item in scenarios
    ]

    selected = scenarios[0]
    if scenario_id:
        match = next((s for s in scenarios if s["id"] == scenario_id), None)
        if match is None:
            raise HTTPException(
                status_code=404,
                detail=f"Scenario '{scenario_id}' not found.",
            )
        selected = match

    notice = bundle.get(
        "simulationNotice",
        "Illustrative simulation values, not real disaster data",
    )
    return selected, notice, available


@router.get("/scenario", response_model=ScenarioResponse)
def get_scenario(
    scenario_id: Optional[str] = Query(default=None, description="Optional scenario ID")
) -> ScenarioResponse:
    selected, notice, available = resolve_scenario(scenario_id)

    return ScenarioResponse(
        **selected,
        simulationNotice=notice,
        isSimulated=True,
        availableScenarios=available,
    )

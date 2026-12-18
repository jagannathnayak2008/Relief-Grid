"""Deterministic decision-support engines for ReliefGrid (Stage 2)."""

from app.engines.scenario_service import (
    load_scenario_by_id,
    apply_whatif_changes,
    ScenarioNotFoundError,
    InvalidWhatIfChangeError,
)
from app.engines.scoring_engine import calculate_zone_priorities, SCORING_WEIGHTS
from app.engines.demand_engine import calculate_resource_demand, ILLUSTRATIVE_DEMAND_CONFIG
from app.engines.logistics_engine import find_available_routes, estimate_eta_minutes
from app.engines.allocation_engine import allocate_relief_resources, DEFAULT_RESERVE_CONFIG
from app.engines.fairness_engine import calculate_fairness
from app.engines.verification_engine import verify_relief_plan
from app.engines.comparison_engine import compare_plans, detect_scenario_changes
from app.engines.plan_builder import build_plan

__all__ = [
    "load_scenario_by_id",
    "apply_whatif_changes",
    "ScenarioNotFoundError",
    "InvalidWhatIfChangeError",
    "calculate_zone_priorities",
    "SCORING_WEIGHTS",
    "calculate_resource_demand",
    "ILLUSTRATIVE_DEMAND_CONFIG",
    "find_available_routes",
    "estimate_eta_minutes",
    "allocate_relief_resources",
    "DEFAULT_RESERVE_CONFIG",
    "calculate_fairness",
    "verify_relief_plan",
    "compare_plans",
    "detect_scenario_changes",
    "build_plan",
]

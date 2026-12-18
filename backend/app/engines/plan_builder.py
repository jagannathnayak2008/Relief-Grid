"""Deterministic plan builder chaining scoring, demand, logistics, allocation, fairness, and verification."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid

from app.engines.scoring_engine import calculate_zone_priorities
from app.engines.demand_engine import calculate_resource_demand
from app.engines.logistics_engine import find_available_routes
from app.engines.allocation_engine import allocate_relief_resources
from app.engines.fairness_engine import calculate_fairness
from app.engines.verification_engine import verify_relief_plan


def build_plan(
    scenario: Dict[str, Any],
    goal: str = "Generate coordinated flood relief response plan",
    plan_id: Optional[str] = None,
    plan_name: Optional[str] = None,
    days: int = 2,
    reserve_ratio: float = 0.0833,
    strategy: str = "balanced",
) -> Dict[str, Any]:
    """Run deterministic engines 2-7 in sequence and return the complete plan bundle.

    Args:
        scenario: Simulated flood scenario dict (`zones`, `warehouses`, `roads`).
        goal: Plain-language goal string (stored as metadata only; never executed).
        plan_id: Optional explicit plan identifier.
        plan_name: Optional explicit plan display name.
        days: Demand duration in days (default 2 days / 48 hours).
        reserve_ratio: Fraction of active water inventory held in emergency reserve.

    Returns:
        Dictionary `{plan, priorities, demand, allocation, routes, fairness, verification}`.
    """
    zones = scenario.get("zones") or []
    warehouses = scenario.get("warehouses") or []
    roads = scenario.get("roads") or []

    priorities = calculate_zone_priorities(zones)
    demand = calculate_resource_demand(zones, days=days)
    routes = find_available_routes(zones, warehouses, roads)
    allocation = allocate_relief_resources(
        ranked_zones=priorities["zones"],
        demand_by_zone=demand["byZone"],
        warehouses=warehouses,
        routes_by_zone=routes["byZone"],
        reserve_ratio=reserve_ratio,
        strategy=strategy,
    )

    plan_zones: List[Dict[str, Any]] = []
    for p_zone in priorities["zones"]:
        zid = p_zone["id"]
        route_info = routes["byZone"].get(zid, {})
        alloc_info = allocation["byZone"].get(zid, {})
        reasons = list(p_zone.get("reasons", []))
        if not route_info.get("routeOpen", False):
            reasons.append("INACCESSIBLE: No open road corridor from any active warehouse.")
        else:
            reasons.append(
                f"Dispatched from {alloc_info.get('warehouse', route_info.get('primaryWarehouse'))} "
                f"via {route_info.get('route')} (~{route_info.get('etaMinutes')} min ETA)."
            )

        plan_zones.append(
            {
                "id": zid,
                "name": p_zone["name"],
                "population": p_zone["population"],
                "severity": p_zone["severity"],
                "vulnerability": p_zone["vulnerability"],
                "score": p_zone["score"],
                "rank": p_zone["rank"],
                "confidence": p_zone["confidence"],
                "factors": p_zone["factors"],
                "reasons": reasons,
                "need": alloc_info.get("need", {"water": 0, "food": 0, "medical": 0}),
                "allocated": alloc_info.get("allocated", {"water": 0, "food": 0, "medical": 0}),
                "shortage": alloc_info.get("shortage", {"water": 0, "food": 0, "medical": 0}),
                "warehouse": alloc_info.get("warehouse", "None"),
                "usedWarehouses": alloc_info.get("usedWarehouses", []),
                "sourceByResource": alloc_info.get("sourceByResource", {}),
                "primaryRoadId": route_info.get("primaryRoadId"),
                "route": route_info.get("route", "No open corridor (Zone inaccessible)"),
                "routeOpen": bool(route_info.get("routeOpen", False)),
                "etaMinutes": route_info.get("etaMinutes"),
                "deliveryStatus": alloc_info.get("deliveryStatus", "Planned"),
            }
        )

    fairness = calculate_fairness(plan_zones)

    metrics = dict(allocation["metrics"])
    metrics["routes"] = routes["openRoutesCount"]
    metrics["totalRoads"] = routes["totalRoadsCount"]
    metrics["inaccessibleZonesCount"] = len(routes["inaccessibleZones"])

    verification = verify_relief_plan(
        plan_zones=plan_zones,
        warehouses=warehouses,
        roads=roads,
        metrics=metrics,
        warehouse_usage=allocation["warehouseUsage"],
    )

    generated_id = plan_id or f"plan-{uuid.uuid4().hex[:8]}"
    display_name = plan_name or f"Plan — {scenario.get('basinName', 'Simulated Flood Response')}"
    sim_notice = scenario.get(
        "simulationNotice",
        "Illustrative simulation values, not real disaster data",
    )

    top_zone = plan_zones[0] if plan_zones else None
    inaccessible_text = (
        f" Inaccessible zones flagged (0 road dispatch): {', '.join(routes['inaccessibleZones'])}."
        if routes["inaccessibleZones"]
        else ""
    )
    report_lines = [
        f"RELIEFGRID SITUATION REPORT — {display_name.upper()} (SIMULATED)",
        f"Notice: {sim_notice}.",
        f"Goal: {goal}",
        f"Scenario: {scenario.get('title', scenario.get('id', 'Simulated Scenario'))}",
        (
            f"Active Warehouses: {metrics['warehouses']} | Open Corridors: {metrics['routes']} of {metrics['totalRoads']} | "
            f"Water Inventory: {metrics['waterInventory']} units ({metrics['emergencyReserveWater']} held in emergency reserve)"
        ),
    ]
    if top_zone:
        report_lines.append(
            f"Top Priority: {top_zone['name']} (Score {top_zone['score']}, Rank 1) allocated "
            f"{top_zone['allocated']['water']} water / {top_zone['allocated']['food']} food / {top_zone['allocated']['medical']} medical "
            f"via {top_zone['route']}."
        )
    report_lines.append(
        f"Unmet Water Shortfall: {metrics['totalWaterShortage']} units across {len(plan_zones)} zones.{inaccessible_text}"
    )
    report_lines.append(
        f"Verification: {'PASSED' if verification['passed'] else 'FAILED'} | Human Approval Status: Pending."
    )

    plan_obj = {
        "id": generated_id,
        "scenarioId": scenario.get("id", "scn-kestrel-flood-01"),
        "name": display_name,
        "status": "Draft",
        "goal": goal,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "simulationNotice": sim_notice,
        "isSimulated": True,
        "aiUsed": False,
        "engineMode": "deterministic",
        "zones": plan_zones,
        "metrics": metrics,
        "fairness": fairness,
        "verification": verification,
        "inaccessibleZones": routes["inaccessibleZones"],
        "report": "\n".join(report_lines),
    }

    return {
        "plan": plan_obj,
        "priorities": priorities,
        "demand": demand,
        "allocation": allocation,
        "routes": routes,
        "fairness": fairness,
        "verification": verification,
    }

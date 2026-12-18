"""Typed Google ADK function tools backed by deterministic ReliefGrid engines and Open-Meteo."""

import copy
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple
import httpx
from google.adk.tools import ToolContext

from app.engines.allocation_engine import allocate_relief_resources as engine_allocate
from app.engines.comparison_engine import detect_scenario_changes as engine_detect_changes
from app.engines.demand_engine import calculate_resource_demand as engine_demand
from app.engines.fairness_engine import calculate_fairness as engine_fairness
from app.engines.logistics_engine import find_available_routes as engine_routes
from app.engines.scenario_service import apply_whatif_changes, load_scenario_by_id
from app.engines.scoring_engine import calculate_zone_priorities as engine_priorities
from app.engines.verification_engine import verify_relief_plan as engine_verify

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_FLOOD_URL = "https://flood-api.open-meteo.com/v1/flood"
RIVER_CACHE_TTL_SECONDS = 15 * 60
_RIVER_DISCHARGE_CACHE: Dict[Tuple[float, float], Tuple[float, Dict[str, Any]]] = {}


def clear_river_discharge_cache() -> None:
    """Clear cached Open-Meteo Flood API river discharge responses (primarily for tests)."""
    _RIVER_DISCHARGE_CACHE.clear()


def get_disaster_scenario(scenario_id: str, tool_context: ToolContext) -> Dict[str, Any]:
    """Load the simulated flood scenario into ADK session state and return a compact overview.

    Args:
        scenario_id: Scenario identifier (e.g. 'scn-kestrel-flood-01' or 'scn-kestrel-surge-02').
        tool_context: ADK tool context for reading/writing session state.

    Returns:
        Compact summary of zones, active warehouses, closed roads, and basin coordinates.
    """
    clean_id = str(scenario_id or "").strip() or None
    scenario = load_scenario_by_id(clean_id)
    pending_changes = tool_context.state.get("pending_changes") or []
    applied_notes: List[str] = []
    if pending_changes:
        scenario, applied_notes = apply_whatif_changes(scenario, pending_changes)

    tool_context.state["scenario"] = scenario
    tool_context.state["applied_changes"] = applied_notes
    map_center = scenario.get("mapCenter") or [3.195, 101.69]
    zones = scenario.get("zones") or []
    warehouses = scenario.get("warehouses") or []
    roads = scenario.get("roads") or []

    return {
        "scenarioId": scenario["id"],
        "title": scenario.get("title"),
        "basinName": scenario.get("basinName"),
        "isSimulated": True,
        "latitude": float(map_center[0]),
        "longitude": float(map_center[1]),
        "zoneCount": len(zones),
        "totalPopulation": sum(int(z.get("population", 0)) for z in zones),
        "criticalZones": [z["id"] for z in zones if z.get("severity") == "Critical"],
        "activeWarehouses": [w["id"] for w in warehouses if w.get("active")],
        "closedRoads": [r["id"] for r in roads if not r.get("open")],
        "appliedChanges": applied_notes,
    }


def get_weather_context(
    latitude: float,
    longitude: float,
    tool_context: ToolContext,
) -> Dict[str, Any]:
    """Fetch live forecast context from Open-Meteo API (5s timeout, 1 retry, no API key).

    Args:
        latitude: Basin centre latitude in decimal degrees.
        longitude: Basin centre longitude in decimal degrees.
        tool_context: ADK tool context storing `weather` in session state.

    Returns:
        Weather summary dict. On failure returns `{available: False, error}` without raising.
    """
    lat = max(-90.0, min(90.0, float(latitude)))
    lng = max(-180.0, min(180.0, float(longitude)))
    last_error = ""

    for attempt in range(2):  # initial attempt + 1 retry
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(
                    OPEN_METEO_URL,
                    params={
                        "latitude": lat,
                        "longitude": lng,
                        "current": "precipitation,rain,weather_code,wind_speed_10m",
                        "timezone": "UTC",
                    },
                )
                resp.raise_for_status()
                payload = resp.json()
                current = payload.get("current") or {}
                precip = float(current.get("precipitation", 0.0) or 0.0)
                rain = float(current.get("rain", 0.0) or 0.0)
                flood_signal = rain >= 10.0 or precip >= 10.0
                result = {
                    "available": True,
                    "source": "open-meteo",
                    "latitude": lat,
                    "longitude": lng,
                    "observedAt": current.get("time"),
                    "precipitationMm": precip,
                    "rainMm": rain,
                    "windSpeedKmh": current.get("wind_speed_10m", 0.0),
                    "weatherCode": current.get("weather_code"),
                    "floodSignalDetected": flood_signal,
                    "contextNote": (
                        "Heavy live rainfall detected; flood scenario remains illustrative simulation."
                        if flood_signal
                        else "Live weather shows no flooding; flood scenario is simulated and live weather is background context only."
                    ),
                    "attempts": attempt + 1,
                }
                tool_context.state["weather"] = result
                return result
        except Exception as exc:
            last_error = str(exc)

    fallback = {
        "available": False,
        "source": "open-meteo",
        "latitude": lat,
        "longitude": lng,
        "error": last_error,
        "attempts": 2,
    }
    tool_context.state["weather"] = fallback
    return fallback


def get_river_discharge(
    latitude: float,
    longitude: float,
    tool_context: ToolContext,
) -> Dict[str, Any]:
    """Fetch live river discharge context from Open-Meteo Flood API (5s timeout, 1 retry, 15-min cache).

    Values are live background context only and must never modify simulated flood scenario data
    or deterministic engine inputs.

    Args:
        latitude: Basin centre latitude in decimal degrees.
        longitude: Basin centre longitude in decimal degrees.
        tool_context: ADK tool context storing `river_discharge` in session state.

    Returns:
        Dict with `{available, source, fetched_at, data}` on success or `{available, source, fetched_at, error}` on failure.
    """
    lat = max(-90.0, min(90.0, float(latitude)))
    lng = max(-180.0, min(180.0, float(longitude)))
    cache_key = (round(lat, 4), round(lng, 4))

    cached_entry = _RIVER_DISCHARGE_CACHE.get(cache_key)
    if cached_entry is not None:
        cached_at_mono, cached_payload = cached_entry
        if (time.monotonic() - cached_at_mono) < RIVER_CACHE_TTL_SECONDS:
            result = copy.deepcopy(cached_payload)
            if isinstance(result.get("data"), dict):
                result["data"]["cached"] = True
            tool_context.state["river_discharge"] = result
            return result

    last_error = ""
    for attempt in range(2):  # initial attempt + 1 retry
        fetched_at = datetime.now(timezone.utc).isoformat()
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(
                    OPEN_METEO_FLOOD_URL,
                    params={
                        "latitude": lat,
                        "longitude": lng,
                        "daily": "river_discharge",
                    },
                )
                resp.raise_for_status()
                payload = resp.json()
                daily = payload.get("daily") or {}
                times = list(daily.get("time") or [])
                values = list(daily.get("river_discharge") or [])
                units = (payload.get("daily_units") or {}).get("river_discharge", "m³/s")

                numeric_pairs = [
                    (times[i] if i < len(times) else None, float(v))
                    for i, v in enumerate(values[:7])
                    if v is not None
                ]
                peak_date, peak_val = (
                    max(numeric_pairs, key=lambda pair: pair[1])
                    if numeric_pairs
                    else (None, None)
                )
                today_val = float(values[0]) if values and values[0] is not None else None
                today_date = times[0] if times else None

                result = {
                    "available": True,
                    "source": "open-meteo-flood",
                    "fetched_at": fetched_at,
                    "data": {
                        "latitude": lat,
                        "longitude": lng,
                        "unit": units,
                        "todayDate": today_date,
                        "todayDischarge": today_val,
                        "peak7DayDischarge": peak_val,
                        "peak7DayDate": peak_date,
                        "daysCount": len(values),
                        "cached": False,
                        "attempts": attempt + 1,
                        "contextNote": (
                            "Live Open-Meteo river discharge is background context only, "
                            "not part of the simulated flood scenario or engine calculations."
                        ),
                    },
                }
                _RIVER_DISCHARGE_CACHE[cache_key] = (time.monotonic(), copy.deepcopy(result))
                tool_context.state["river_discharge"] = result
                return result
        except Exception as exc:
            last_error = str(exc)

    fallback = {
        "available": False,
        "source": "open-meteo-flood",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "error": last_error,
    }
    tool_context.state["river_discharge"] = fallback
    return fallback


def calculate_resource_demand(tool_context: ToolContext) -> Dict[str, Any]:
    """Calculate illustrative 48-hour water, food, and medical demand from state `scenario`.

    Args:
        tool_context: ADK tool context containing `scenario`.

    Returns:
        Compact summary of basin demand totals and per-zone demand counts.
    """
    scenario = tool_context.state.get("scenario")
    if not scenario:
        return {"error": "Scenario missing in state; call get_disaster_scenario first."}

    demand = engine_demand(scenario.get("zones") or [], days=2)
    tool_context.state["demand"] = demand
    return {
        "days": demand["days"],
        "isIllustrative": True,
        "totals": demand["totals"],
        "zonesCount": len(demand["byZone"]),
    }


def calculate_zone_priorities(tool_context: ToolContext) -> Dict[str, Any]:
    """Score and rank flood zones from state `scenario` using fixed 40/30/20/10 weights.

    Args:
        tool_context: ADK tool context containing `scenario`.

    Returns:
        Compact ranking list with zone IDs, ranks, and scores.
    """
    scenario = tool_context.state.get("scenario")
    if not scenario:
        return {"error": "Scenario missing in state; call get_disaster_scenario first."}

    priorities = engine_priorities(scenario.get("zones") or [])
    tool_context.state["priorities"] = priorities
    return {
        "weights": priorities["weights"],
        "ranking": [
            {"rank": z["rank"], "zoneId": z["id"], "score": z["score"], "severity": z["severity"]}
            for z in priorities["zones"]
        ],
    }


def find_available_routes(tool_context: ToolContext) -> Dict[str, Any]:
    """Compute open warehouse-to-zone supply routes from state `scenario`.

    Args:
        tool_context: ADK tool context containing `scenario`.

    Returns:
        Compact routing summary including open route count and inaccessible zones.
    """
    scenario = tool_context.state.get("scenario")
    if not scenario:
        return {"error": "Scenario missing in state; call get_disaster_scenario first."}

    routes = engine_routes(
        scenario.get("zones") or [],
        scenario.get("warehouses") or [],
        scenario.get("roads") or [],
    )
    tool_context.state["routes"] = routes
    return {
        "openRoutesCount": routes["openRoutesCount"],
        "totalRoadsCount": routes["totalRoadsCount"],
        "activeWarehouses": routes["activeWarehouseIds"],
        "inaccessibleZones": routes["inaccessibleZones"],
    }


def allocate_relief_resources(strategy: str, tool_context: ToolContext) -> Dict[str, Any]:
    """Allocate active warehouse stock across ranked zones using `'priority_first'` or `'balanced'`.

    Args:
        strategy: Allocation strategy — `'priority_first'` or `'balanced'`.
        tool_context: ADK tool context containing `scenario`, `priorities`, `demand`, and `routes`.

    Returns:
        Compact allocation summary with strategy used, totals, emergency reserve, and shortage.
    """
    scenario = tool_context.state.get("scenario")
    priorities = tool_context.state.get("priorities")
    demand = tool_context.state.get("demand")
    routes = tool_context.state.get("routes")
    if not (scenario and priorities and demand and routes):
        return {"error": "Missing scenario, priorities, demand, or routes in session state."}

    clean_strategy = "balanced" if str(strategy or "").strip().lower() == "balanced" else "priority_first"
    allocation = engine_allocate(
        ranked_zones=priorities["zones"],
        demand_by_zone=demand["byZone"],
        warehouses=scenario.get("warehouses") or [],
        routes_by_zone=routes["byZone"],
        strategy=clean_strategy,
    )
    tool_context.state["allocation"] = allocation
    round_num = int(tool_context.state.get("allocation_round", 0)) + 1
    tool_context.state["allocation_round"] = round_num

    return {
        "round": round_num,
        "strategy": clean_strategy,
        "metrics": allocation["metrics"],
        "zoneWaterCoverage": {
            zid: f"{info['allocated']['water']}/{info['need']['water']}"
            for zid, info in allocation["byZone"].items()
        },
    }


def assemble_plan_zones(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Build unified plan zone objects cleanly from engine state (never LLM text)."""
    priorities = state.get("priorities") or {}
    routes = state.get("routes") or {}
    allocation = state.get("allocation") or {}

    plan_zones: List[Dict[str, Any]] = []
    for p_zone in priorities.get("zones") or []:
        zid = p_zone["id"]
        route_info = (routes.get("byZone") or {}).get(zid, {})
        alloc_info = (allocation.get("byZone") or {}).get(zid, {})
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
    return plan_zones


def verify_relief_plan(tool_context: ToolContext) -> Dict[str, Any]:
    """Run deterministic constraint verification and fairness checks on the candidate allocation.

    Args:
        tool_context: ADK tool context containing `scenario`, `priorities`, `routes`, and `allocation`.

    Returns:
        Verification verdict (`passed`, `checks`, `issues`) plus fairness summary and round number.
    """
    scenario = tool_context.state.get("scenario")
    allocation = tool_context.state.get("allocation")
    routes = tool_context.state.get("routes")
    if not (scenario and allocation and routes):
        return {"error": "Allocation missing from state; call allocate_relief_resources first."}

    state_dict = (
        tool_context.state.to_dict()
        if hasattr(tool_context.state, "to_dict")
        else dict(tool_context.state)
    )
    plan_zones = assemble_plan_zones(state_dict)
    fairness = engine_fairness(plan_zones)
    metrics = dict(allocation["metrics"])
    metrics["routes"] = routes["openRoutesCount"]
    metrics["totalRoads"] = routes["totalRoadsCount"]
    metrics["inaccessibleZonesCount"] = len(routes["inaccessibleZones"])

    verification = engine_verify(
        plan_zones=plan_zones,
        warehouses=scenario.get("warehouses") or [],
        roads=scenario.get("roads") or [],
        metrics=metrics,
        warehouse_usage=allocation["warehouseUsage"],
    )

    rounds: List[Dict[str, Any]] = list(tool_context.state.get("review_rounds") or [])
    round_num = len(rounds) + 1
    rounds.append(
        {
            "round": round_num,
            "strategy": allocation.get("strategy", "priority_first"),
            "passed": verification["passed"],
            "issues": verification["issues"],
            "checks": verification["checks"],
            "minCoverage": fairness["minCoverage"],
            "fairnessGap": fairness["gap"],
        }
    )

    tool_context.state["plan_zones"] = plan_zones
    tool_context.state["metrics"] = metrics
    tool_context.state["fairness"] = fairness
    tool_context.state["verification"] = verification
    tool_context.state["review_rounds"] = rounds

    return {
        "round": round_num,
        "strategy": allocation.get("strategy"),
        "passed": verification["passed"],
        "issues": verification["issues"],
        "failedChecks": [c["name"] for c in verification["checks"] if not c["passed"]],
        "fairness": {
            "minCoverage": fairness["minCoverage"],
            "maxCoverage": fairness["maxCoverage"],
            "gap": fairness["gap"],
            "underServedZones": fairness["underServedZones"],
        },
    }


def approve_plan_and_exit_loop(tool_context: ToolContext) -> Dict[str, Any]:
    """Signal the ADK LoopAgent to exit cleanly once plan verification passes.

    Args:
        tool_context: ADK tool context whose actions escalate to exit the review loop.

    Returns:
        Confirmation dict noting loop escalation was triggered.
    """
    tool_context.actions.escalate = True
    tool_context.actions.skip_summarization = True
    return {"loopExited": True, "reason": "Verification checks passed."}


def detect_scenario_changes(tool_context: ToolContext) -> Dict[str, Any]:
    """Detect which scenario inputs changed and which baseline zone allocations are affected.

    Args:
        tool_context: ADK tool context containing `baseline_plan`, `pending_changes`, and `scenario`.

    Returns:
        Summary of changed inputs and affected baseline zones.
    """
    baseline_plan = tool_context.state.get("baseline_plan")
    pending_changes = tool_context.state.get("pending_changes") or []
    if not pending_changes:
        skipped = {
            "skipped": True,
            "changedInputs": [],
            "affectedZones": [],
            "summary": "No scenario changes supplied; skipped change detection.",
        }
        tool_context.state["change_detection"] = skipped
        return skipped
    scenario = tool_context.state.get("scenario")
    result = engine_detect_changes(
        baseline_plan=baseline_plan,
        changes=pending_changes,
        mutated_scenario=scenario,
    )
    tool_context.state["change_detection"] = result
    return result

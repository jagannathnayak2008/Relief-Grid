"""Deterministic plan verification and safety-constraint audit engine."""

from typing import Any, Dict, List, Optional

RESOURCES = ("water", "food", "medical")
DEFAULT_MIN_CRITICAL_COVERAGE = 0.50
DEFAULT_MIN_REACHABLE_COVERAGE = 0.25
DEFAULT_MAX_FAIRNESS_GAP = 0.75


def _road_from(road: Dict[str, Any]) -> str:
    return str(road.get("from") or road.get("from_") or "")


def verify_relief_plan(
    plan_zones: List[Dict[str, Any]],
    warehouses: List[Dict[str, Any]],
    roads: List[Dict[str, Any]],
    metrics: Dict[str, Any],
    warehouse_usage: Optional[Dict[str, Dict[str, int]]] = None,
    min_critical_coverage: float = DEFAULT_MIN_CRITICAL_COVERAGE,
    min_reachable_coverage: float = DEFAULT_MIN_REACHABLE_COVERAGE,
    max_fairness_gap: float = DEFAULT_MAX_FAIRNESS_GAP,
) -> Dict[str, Any]:
    """Verify safety, feasibility, and coverage invariants of a relief plan.

    Checks:
        (a) No allocation exceeds active warehouse stock.
        (b) No closed road or inactive warehouse is used; inaccessible zones get 0 road allocation.
        (c) Emergency water reserve is preserved.
        (d) Critical zones meet minimum water coverage threshold.
        (e) Reachable zones meet minimum fairness floor when inventory allows.

    Args:
        plan_zones: List of zone plan dictionaries.
        warehouses: Scenario warehouse definitions.
        roads: Scenario road definitions.
        metrics: Plan metrics dictionary.
        warehouse_usage: Optional per-warehouse resource usage map.
        min_critical_coverage: Minimum required water coverage ratio for Critical zones.

    Returns:
        Dictionary `{passed, checks: [{name, passed, detail}], issues, inaccessibleZones}`.
    """
    issues: List[str] = []
    checks: List[Dict[str, Any]] = []

    warehouse_map = {str(w.get("id", "")): w for w in (warehouses or [])}
    active_warehouse_ids = {wid for wid, w in warehouse_map.items() if bool(w.get("active", False))}
    road_map = {str(r.get("id", "")): r for r in (roads or [])}

    # (a) No allocation exceeds active warehouse stock
    stock_ok = True
    for res in RESOURCES:
        active_cap = sum(
            max(0, int((warehouse_map[wid].get("stock") or {}).get(res, 0) or 0))
            for wid in active_warehouse_ids
        )
        used_total = sum(int((z.get("allocated") or {}).get(res, 0) or 0) for z in (plan_zones or []))
        if used_total > active_cap:
            stock_ok = False
            issues.append(f"Total allocated {res} ({used_total}) exceeds active stock ({active_cap}).")

    if warehouse_usage:
        for wid, usage in warehouse_usage.items():
            wh = warehouse_map.get(wid)
            total_used = sum(int(usage.get(res, 0) or 0) for res in RESOURCES)
            if wh is None or not bool(wh.get("active", False)):
                if total_used > 0:
                    stock_ok = False
                    issues.append(f"Inactive or unknown warehouse '{wid}' assigned {total_used} units.")
                continue
            wh_stock = wh.get("stock") or {}
            for res in RESOURCES:
                u_val = int(usage.get(res, 0) or 0)
                s_val = int(wh_stock.get(res, 0) or 0)
                if u_val > s_val:
                    stock_ok = False
                    issues.append(f"Warehouse '{wid}' over-allocated {res}: {u_val} > {s_val}.")

    checks.append(
        {
            "name": "no_stock_exceeded",
            "passed": stock_ok,
            "detail": (
                "All allocations remain within active warehouse stock limits."
                if stock_ok
                else "Warehouse stock limit violation detected."
            ),
        }
    )

    # (b) No closed road or inactive warehouse is used
    roads_ok = True
    inaccessible_zones: List[str] = []
    for z in plan_zones or []:
        zid = str(z.get("id", ""))
        valid_open_roads = [
            r for r in road_map.values()
            if bool(r.get("open", False))
            and str(r.get("to", "")) == zid
            and _road_from(r) in active_warehouse_ids
        ]
        route_open = bool(z.get("routeOpen", False))
        alloc = z.get("allocated") or {}
        total_z_alloc = sum(int(alloc.get(res, 0) or 0) for res in RESOURCES)

        if not valid_open_roads:
            inaccessible_zones.append(zid)
            if route_open or total_z_alloc > 0:
                roads_ok = False
                issues.append(f"Inaccessible zone '{zid}' must have routeOpen=False and 0 allocation.")
        else:
            primary_road_id = z.get("primaryRoadId")
            if primary_road_id:
                road_obj = road_map.get(str(primary_road_id))
                if (
                    road_obj is None
                    or not bool(road_obj.get("open", False))
                    or _road_from(road_obj) not in active_warehouse_ids
                ):
                    roads_ok = False
                    issues.append(f"Zone '{zid}' assigned closed/invalid road '{primary_road_id}'.")

        for wid in z.get("usedWarehouses") or []:
            if str(wid) not in active_warehouse_ids:
                roads_ok = False
                issues.append(f"Zone '{zid}' uses inactive warehouse '{wid}'.")

    checks.append(
        {
            "name": "no_closed_roads_used",
            "passed": roads_ok,
            "detail": (
                f"Only open corridors from active warehouses used; inaccessible zones: {inaccessible_zones}."
                if roads_ok
                else "Closed road or inactive warehouse usage detected."
            ),
        }
    )

    # (c) Emergency water reserve preserved
    water_inventory = int(metrics.get("waterInventory", 0) or 0)
    reserve_water = int(metrics.get("emergencyReserveWater", 0) or 0)
    total_alloc_water = sum(int((z.get("allocated") or {}).get("water", 0) or 0) for z in (plan_zones or []))
    reserve_ok = total_alloc_water <= max(0, water_inventory - reserve_water)
    if not reserve_ok:
        issues.append(
            f"Allocated water ({total_alloc_water}) violates emergency reserve ({reserve_water} of {water_inventory})."
        )
    checks.append(
        {
            "name": "emergency_reserve_kept",
            "passed": reserve_ok,
            "detail": f"Allocated water {total_alloc_water} <= allocatable cap {max(0, water_inventory - reserve_water)} (reserve {reserve_water}).",
        }
    )

    # (d) Critical zones meet minimum coverage
    critical_failures: List[str] = []
    critical_zones = [z for z in (plan_zones or []) if str(z.get("severity", "")) == "Critical"]
    for cz in critical_zones:
        w_need = max(0, int((cz.get("need") or {}).get("water", 0) or 0))
        w_alloc = max(0, int((cz.get("allocated") or {}).get("water", 0) or 0))
        if w_need > 0:
            cov = w_alloc / w_need
            if cov < min_critical_coverage:
                critical_failures.append(f"Zone {cz.get('id')} ({cov:.0%})")
                issues.append(
                    f"Critical zone '{cz.get('id')}' water coverage {cov:.0%} is below {min_critical_coverage:.0%} minimum."
                )

    critical_ok = len(critical_failures) == 0
    checks.append(
        {
            "name": "critical_zones_minimum_coverage",
            "passed": critical_ok,
            "detail": (
                f"All {len(critical_zones)} Critical zone(s) meet >= {min_critical_coverage:.0%} water coverage."
                if critical_ok
                else f"Critical zone(s) below {min_critical_coverage:.0%} water coverage: {', '.join(critical_failures)}."
            ),
        }
    )

    # (e) Reachable zones fairness floor (triggers Round 2 balanced revision when a reachable zone is starved)
    fairness_failures: List[str] = []
    reachable_coverages: List[float] = []
    allocatable_water = max(0, water_inventory - reserve_water)
    if min_reachable_coverage > 0 and allocatable_water > 0:
        for rz in plan_zones or []:
            if not bool(rz.get("routeOpen", False)):
                continue
            w_need = max(0, int((rz.get("need") or {}).get("water", 0) or 0))
            w_alloc = max(0, int((rz.get("allocated") or {}).get("water", 0) or 0))
            if w_need > 0:
                cov = w_alloc / w_need
                reachable_coverages.append(cov)
                if cov < min_reachable_coverage:
                    fairness_failures.append(f"Zone {rz.get('id')} ({cov:.0%})")
                    issues.append(
                        f"Reachable zone '{rz.get('id')}' water coverage {cov:.0%} is below {min_reachable_coverage:.0%} fairness floor."
                    )

        if reachable_coverages:
            gap = max(reachable_coverages) - min(reachable_coverages)
            if gap > max_fairness_gap:
                fairness_failures.append(f"gap {gap:.0%} > {max_fairness_gap:.0%}")
                issues.append(
                    f"Reachable fairness gap {gap:.0%} exceeds {max_fairness_gap:.0%} limit."
                )

    fairness_ok = len(fairness_failures) == 0
    checks.append(
        {
            "name": "reachable_zones_fairness_floor",
            "passed": fairness_ok,
            "detail": (
                f"All reachable zones meet >= {min_reachable_coverage:.0%} water coverage floor."
                if fairness_ok
                else f"Fairness check failed ({', '.join(fairness_failures)}). Re-allocate with balanced strategy."
            ),
        }
    )

    passed = all(c["passed"] for c in checks)
    return {
        "passed": passed,
        "checks": checks,
        "issues": issues,
        "inaccessibleZones": inaccessible_zones,
    }

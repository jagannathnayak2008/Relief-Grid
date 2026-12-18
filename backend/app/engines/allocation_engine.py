"""Deterministic resource allocation engine supporting priority_first and balanced strategies."""

from typing import Any, Dict, List

RESOURCES = ("water", "food", "medical")
VALID_STRATEGIES = ("priority_first", "balanced")

DEFAULT_RESERVE_CONFIG: Dict[str, Any] = {
    "waterReserveRatio": 0.0833,
    "minWaterReserveUnits": 20,
    "balancedFloorRatio": 0.35,
}


def compute_emergency_water_reserve(
    total_water: int,
    reserve_ratio: float = DEFAULT_RESERVE_CONFIG["waterReserveRatio"],
    min_reserve_units: int = DEFAULT_RESERVE_CONFIG["minWaterReserveUnits"],
) -> int:
    """Calculate the emergency water reserve that must never be allocated."""
    if total_water <= 0:
        return 0
    safe_ratio = max(0.0, min(0.5, float(reserve_ratio)))
    desired = max(int(min_reserve_units), round(total_water * safe_ratio))
    return min(total_water, desired)


def allocate_relief_resources(
    ranked_zones: List[Dict[str, Any]],
    demand_by_zone: Dict[str, Dict[str, int]],
    warehouses: List[Dict[str, Any]],
    routes_by_zone: Dict[str, Dict[str, Any]],
    reserve_ratio: float = DEFAULT_RESERVE_CONFIG["waterReserveRatio"],
    strategy: str = "priority_first",
    min_floor_ratio: float = DEFAULT_RESERVE_CONFIG["balancedFloorRatio"],
) -> Dict[str, Any]:
    """Allocate active warehouse stock across ranked zones using open corridors only.

    Strategies:
        - `"priority_first"`: allocates strictly in priority rank order (`rank` 1 first).
        - `"balanced"`: first guarantees a minimum coverage floor (`min_floor_ratio`) for each
          reachable zone, then allocates remaining stock in priority rank order.

    Guarantees:
        - Draws only from active warehouses connected via open roads.
        - Never exceeds any warehouse's stock or total active stock minus emergency reserve.
        - Inaccessible zones receive 0 allocation and full shortage.
    """
    clean_strategy = str(strategy or "priority_first").strip().lower()
    if clean_strategy not in VALID_STRATEGIES:
        raise ValueError(f"Unsupported allocation strategy '{strategy}'. Expected one of {VALID_STRATEGIES}.")

    safe_floor = max(0.0, min(1.0, float(min_floor_ratio)))
    active_warehouses = [wh for wh in (warehouses or []) if bool(wh.get("active", False))]

    remaining_stock: Dict[str, Dict[str, int]] = {}
    warehouse_usage: Dict[str, Dict[str, int]] = {
        str(wh.get("id", "")): {res: 0 for res in RESOURCES}
        for wh in (warehouses or [])
    }
    total_inventory = {res: 0 for res in RESOURCES}

    for wh in active_warehouses:
        wid = str(wh.get("id", ""))
        stock = wh.get("stock") or {}
        counts = {res: max(0, int(stock.get(res, 0) or 0)) for res in RESOURCES}
        remaining_stock[wid] = dict(counts)
        for res in RESOURCES:
            total_inventory[res] += counts[res]

    reserve_water = compute_emergency_water_reserve(total_inventory["water"], reserve_ratio)
    global_remaining = {
        "water": max(0, total_inventory["water"] - reserve_water),
        "food": total_inventory["food"],
        "medical": total_inventory["medical"],
    }

    allocated_map: Dict[str, Dict[str, int]] = {}
    source_by_resource_map: Dict[str, Dict[str, List[str]]] = {}
    used_warehouses_map: Dict[str, List[str]] = {}
    need_map: Dict[str, Dict[str, int]] = {}

    for zone in ranked_zones or []:
        zid = str(zone.get("id", ""))
        need_map[zid] = {
            res: max(0, int((demand_by_zone.get(zid) or {}).get(res, 0) or 0))
            for res in RESOURCES
        }
        allocated_map[zid] = {res: 0 for res in RESOURCES}
        source_by_resource_map[zid] = {res: [] for res in RESOURCES}
        used_warehouses_map[zid] = []

    def _allocate_for_zone(zid: str, res: str, target_total: int) -> None:
        route_info = routes_by_zone.get(zid) or {}
        if not route_info.get("routeOpen", False):
            return
        candidates = route_info.get("candidateRoutes") or []
        capped_target = min(target_total, need_map[zid][res])
        for cand in candidates:
            if allocated_map[zid][res] >= capped_target or global_remaining[res] <= 0:
                break
            wid = str(cand.get("warehouseId", ""))
            if wid not in remaining_stock:
                continue
            avail = remaining_stock[wid][res]
            if avail <= 0:
                continue
            take = min(capped_target - allocated_map[zid][res], avail, global_remaining[res])
            if take > 0:
                remaining_stock[wid][res] -= take
                warehouse_usage[wid][res] += take
                global_remaining[res] -= take
                allocated_map[zid][res] += take
                if wid not in source_by_resource_map[zid][res]:
                    source_by_resource_map[zid][res].append(wid)
                if wid not in used_warehouses_map[zid]:
                    used_warehouses_map[zid].append(wid)

    # Pass 1 (balanced only): reserve minimum coverage floor for every reachable zone
    # Lowest-connectivity zones get their floor first so single-depot zones are not starved.
    if clean_strategy == "balanced":
        reachable_for_floor = sorted(
            [
                z for z in (ranked_zones or [])
                if (routes_by_zone.get(str(z.get("id", ""))) or {}).get("routeOpen", False)
            ],
            key=lambda z: (
                len((routes_by_zone.get(str(z.get("id", ""))) or {}).get("candidateRoutes") or []),
                int(z.get("rank", 999)),
            ),
        )
        for zone in reachable_for_floor:
            zid = str(zone.get("id", ""))
            for res in RESOURCES:
                floor_units = round(need_map[zid][res] * safe_floor)
                if floor_units > 0:
                    _allocate_for_zone(zid, res, floor_units)

    # Main / Pass 2: allocate up to full need strictly in priority rank order
    for zone in ranked_zones or []:
        zid = str(zone.get("id", ""))
        for res in RESOURCES:
            _allocate_for_zone(zid, res, need_map[zid][res])

    by_zone: Dict[str, Dict[str, Any]] = {}
    total_allocated = {res: 0 for res in RESOURCES}
    total_need = {res: 0 for res in RESOURCES}
    total_shortage = {res: 0 for res in RESOURCES}

    for zone in ranked_zones or []:
        zid = str(zone.get("id", ""))
        need = need_map[zid]
        allocated = allocated_map[zid]
        shortage = {res: max(0, need[res] - allocated[res]) for res in RESOURCES}

        for res in RESOURCES:
            total_need[res] += need[res]
            total_allocated[res] += allocated[res]
            total_shortage[res] += shortage[res]

        route_info = routes_by_zone.get(zid) or {}
        route_open = bool(route_info.get("routeOpen", False))
        if not route_open:
            wh_label = "None"
            delivery_status = "Inaccessible"
        elif used_warehouses_map[zid]:
            wh_label = " + ".join(used_warehouses_map[zid])
            delivery_status = "Planned"
        else:
            wh_label = str(route_info.get("primaryWarehouse", "None"))
            delivery_status = "Unstocked"

        by_zone[zid] = {
            "zoneId": zid,
            "need": need,
            "allocated": allocated,
            "shortage": shortage,
            "warehouse": wh_label,
            "usedWarehouses": used_warehouses_map[zid],
            "sourceByResource": {
                res: (" + ".join(wids) if wids else "None")
                for res, wids in source_by_resource_map[zid].items()
            },
            "deliveryStatus": delivery_status,
        }

    return {
        "strategy": clean_strategy,
        "reserveConfig": {
            "waterReserveRatio": reserve_ratio,
            "emergencyReserveWater": reserve_water,
            "balancedFloorRatio": safe_floor,
        },
        "byZone": by_zone,
        "warehouseUsage": warehouse_usage,
        "remainingStock": remaining_stock,
        "metrics": {
            "warehouses": len(active_warehouses),
            "waterInventory": total_inventory["water"],
            "foodInventory": total_inventory["food"],
            "medicalInventory": total_inventory["medical"],
            "emergencyReserveWater": reserve_water,
            "totalAllocatedWater": total_allocated["water"],
            "totalAllocatedFood": total_allocated["food"],
            "totalAllocatedMedical": total_allocated["medical"],
            "totalWaterNeed": total_need["water"],
            "totalFoodNeed": total_need["food"],
            "totalMedicalNeed": total_need["medical"],
            "totalWaterShortage": total_shortage["water"],
        },
    }

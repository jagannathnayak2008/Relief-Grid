"""Deterministic convoy routing and accessibility engine (open roads only)."""

from typing import Any, Dict, List


def _road_from(road: Dict[str, Any]) -> str:
    return str(road.get("from") or road.get("from_") or "")


def estimate_eta_minutes(distance_km: float) -> int:
    """Estimate convoy travel duration in minutes from road distance in kilometres."""
    safe_dist = max(0.5, float(distance_km))
    return max(8, round(safe_dist * 4.2))


def find_available_routes(
    zones: List[Dict[str, Any]],
    warehouses: List[Dict[str, Any]],
    roads: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Select open warehouse-to-zone routes and mark unreachable zones as inaccessible.

    Never selects closed roads (`open == False`) or inactive warehouses (`active == False`).

    Args:
        zones: Scenario flood zone dictionaries.
        warehouses: Scenario warehouse dictionaries.
        roads: Scenario road dictionaries.

    Returns:
        Dictionary with `byZone`, `inaccessibleZones`, `openRoutesCount`,
        `totalRoadsCount`, and `activeWarehouseIds`.
    """
    active_warehouse_ids = {
        str(wh.get("id", "")) for wh in (warehouses or []) if bool(wh.get("active", False))
    }

    open_roads = [r for r in (roads or []) if bool(r.get("open", False))]
    usable_roads = [r for r in open_roads if _road_from(r) in active_warehouse_ids]

    by_zone: Dict[str, Dict[str, Any]] = {}
    inaccessible_zones: List[str] = []

    for zone in zones or []:
        zid = str(zone.get("id", ""))
        candidates = [r for r in usable_roads if str(r.get("to", "")) == zid]
        candidates.sort(key=lambda r: (float(r.get("distanceKm", 9999.0)), str(r.get("id", ""))))

        if not candidates:
            inaccessible_zones.append(zid)
            by_zone[zid] = {
                "zoneId": zid,
                "routeOpen": False,
                "inaccessible": True,
                "primaryWarehouse": "None",
                "primaryRoadId": None,
                "route": "No open corridor (Zone inaccessible)",
                "etaMinutes": None,
                "candidateRoutes": [],
            }
            continue

        formatted = [
            {
                "roadId": str(r.get("id", "")),
                "warehouseId": _road_from(r),
                "label": str(r.get("label", "")),
                "distanceKm": float(r.get("distanceKm", 0.0)),
                "etaMinutes": estimate_eta_minutes(float(r.get("distanceKm", 1.0))),
            }
            for r in candidates
        ]
        best = formatted[0]
        by_zone[zid] = {
            "zoneId": zid,
            "routeOpen": True,
            "inaccessible": False,
            "primaryWarehouse": best["warehouseId"],
            "primaryRoadId": best["roadId"],
            "route": f"{best['roadId']} ({best['label']})",
            "etaMinutes": best["etaMinutes"],
            "candidateRoutes": formatted,
        }

    return {
        "byZone": by_zone,
        "inaccessibleZones": inaccessible_zones,
        "openRoutesCount": len(usable_roads),
        "totalOpenRoads": len(open_roads),
        "totalRoadsCount": len(roads or []),
        "activeWarehouseIds": sorted(active_warehouse_ids),
    }

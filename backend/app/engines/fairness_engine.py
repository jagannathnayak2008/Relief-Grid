"""Deterministic allocation fairness and coverage parity engine."""

from typing import Any, Dict, List

RESOURCES = ("water", "food", "medical")


def calculate_fairness(
    plan_zones: List[Dict[str, Any]],
    under_served_ratio_of_avg: float = 0.65,
) -> Dict[str, Any]:
    """Compute per-zone coverage ratios, min/max/gap metrics, and underserved flags.

    Coverage per zone is `sum(allocated) / sum(need)` (or 1.0 when `need` is 0).

    Args:
        plan_zones: Combined zone entries containing `id`, `need`, `allocated`, and `routeOpen`.
        under_served_ratio_of_avg: Threshold fraction of average coverage below which a zone is flagged.

    Returns:
        Dictionary with `coverageByZone`, `minCoverage`, `maxCoverage`, `averageCoverage`,
        `gap`, `fairnessScore`, and `underServedZones`.
    """
    coverage_by_zone: Dict[str, Dict[str, Any]] = {}
    overall_ratios: List[float] = []

    for zone in plan_zones or []:
        zid = str(zone.get("id", ""))
        need = zone.get("need") or {}
        alloc = zone.get("allocated") or {}

        total_need = sum(max(0, int(need.get(r, 0) or 0)) for r in RESOURCES)
        total_alloc = sum(max(0, int(alloc.get(r, 0) or 0)) for r in RESOURCES)

        per_res = {}
        for r in RESOURCES:
            n_val = max(0, int(need.get(r, 0) or 0))
            a_val = max(0, int(alloc.get(r, 0) or 0))
            per_res[r] = round(a_val / n_val, 3) if n_val > 0 else 1.0

        overall = round(total_alloc / total_need, 3) if total_need > 0 else 1.0
        overall_ratios.append(overall)
        coverage_by_zone[zid] = {
            "zoneId": zid,
            "overallCoverage": overall,
            "byResource": per_res,
            "routeOpen": bool(zone.get("routeOpen", True)),
        }

    if not overall_ratios:
        return {
            "coverageByZone": {},
            "minCoverage": 0.0,
            "maxCoverage": 0.0,
            "averageCoverage": 0.0,
            "gap": 0.0,
            "fairnessScore": 100,
            "underServedZones": [],
        }

    min_cov = min(overall_ratios)
    max_cov = max(overall_ratios)
    avg_cov = round(sum(overall_ratios) / len(overall_ratios), 3)
    gap = round(max_cov - min_cov, 3)

    under_served_zones: List[Dict[str, Any]] = []
    threshold = avg_cov * under_served_ratio_of_avg
    for zid, info in coverage_by_zone.items():
        cov = info["overallCoverage"]
        if avg_cov > 0 and cov < threshold:
            reason = (
                "No open supply corridor"
                if not info["routeOpen"]
                else f"Coverage {cov:.0%} is well below basin average {avg_cov:.0%}"
            )
            under_served_zones.append(
                {
                    "zoneId": zid,
                    "coverage": cov,
                    "averageCoverage": avg_cov,
                    "reason": reason,
                }
            )

    return {
        "coverageByZone": coverage_by_zone,
        "minCoverage": min_cov,
        "maxCoverage": max_cov,
        "averageCoverage": avg_cov,
        "gap": gap,
        "fairnessScore": max(0, min(100, round((1.0 - gap) * 100))),
        "underServedZones": under_served_zones,
    }

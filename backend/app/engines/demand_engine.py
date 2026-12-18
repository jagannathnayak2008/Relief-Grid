"""Deterministic relief resource demand calculation engine (illustrative rates)."""

from typing import Any, Dict, List

ILLUSTRATIVE_DEMAND_CONFIG: Dict[str, Any] = {
    "isIllustrative": True,
    "notice": "Illustrative simulated demand coefficients, not real clinical or field standards.",
    "defaultDays": 2,  # 48-hour response horizon
    "perPersonPerDay": {
        "water": 0.050,    # illustrative water units per person per day
        "food": 0.045,     # illustrative food packs per person per day
        "medical": 0.022,  # illustrative medical kits per person per day
    },
    "severityMultipliers": {
        "Critical": 1.25,
        "High": 1.15,
        "Medium": 1.00,
        "Low": 0.85,
    },
}


def calculate_resource_demand(
    zones: List[Dict[str, Any]],
    days: int = 2,
) -> Dict[str, Any]:
    """Calculate deterministic water, food, and medical demand per zone.

    Formula: `population * per_person_per_day * days * severity_multiplier`.

    Args:
        zones: List of zone dictionaries containing `id`, `population`, and `severity`.
        days: Planning duration in days (default 2 days / 48 hours).

    Returns:
        Dictionary with `config`, `days`, `byZone`, and basin-wide `totals`.
    """
    safe_days = max(1, int(days or ILLUSTRATIVE_DEMAND_CONFIG["defaultDays"]))
    rates = ILLUSTRATIVE_DEMAND_CONFIG["perPersonPerDay"]
    multipliers = ILLUSTRATIVE_DEMAND_CONFIG["severityMultipliers"]

    by_zone: Dict[str, Dict[str, int]] = {}
    totals = {"water": 0, "food": 0, "medical": 0}

    for zone in zones or []:
        zid = str(zone.get("id", ""))
        population = max(0, int(zone.get("population", 0) or 0))
        severity = str(zone.get("severity", "Medium"))
        sev_mult = float(multipliers.get(severity, 1.00))

        if population == 0:
            need = {"water": 0, "food": 0, "medical": 0}
        else:
            need = {
                "water": max(1, round(population * rates["water"] * safe_days * sev_mult)),
                "food": max(1, round(population * rates["food"] * safe_days * sev_mult)),
                "medical": max(1, round(population * rates["medical"] * safe_days * sev_mult)),
            }

        by_zone[zid] = need
        for res in ("water", "food", "medical"):
            totals[res] += need[res]

    return {
        "days": safe_days,
        "isIllustrative": True,
        "config": ILLUSTRATIVE_DEMAND_CONFIG,
        "byZone": by_zone,
        "totals": totals,
    }

"""Deterministic multi-factor zone priority scoring and ranking engine."""

from typing import Any, Dict, List

SCORING_WEIGHTS: Dict[str, float] = {
    "severity": 0.40,
    "population": 0.30,
    "vulnerability": 0.20,
    "access": 0.10,
}


def calculate_zone_priorities(zones: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Score (0-100) and rank flood zones using transparent fixed factor weights.

    Composite score = 40% severity + 30% normalised population + 20% vulnerability + 10% access difficulty.

    Args:
        zones: List of flood zone dicts from a simulated scenario.

    Returns:
        Dictionary with `weights` config and `zones` (sorted descending by priority score).
    """
    if not zones:
        return {"weights": dict(SCORING_WEIGHTS), "zones": []}

    max_population = max(max(0, int(z.get("population", 0) or 0)) for z in zones)
    scored: List[Dict[str, Any]] = []

    for zone in zones:
        population = max(0, int(zone.get("population", 0) or 0))
        severity_raw = max(0, min(100, int(round(float(zone.get("severityScore", 0) or 0)))))
        vulnerability_raw = max(
            0, min(100, int(round(float(zone.get("vulnerabilityScore", 0) or 0))))
        )
        access_raw = max(0, min(100, int(round(float(zone.get("accessScore", 0) or 0)))))
        pop_norm = round((population / max_population) * 100) if max_population > 0 else 0

        score = max(
            0,
            min(
                100,
                round(
                    SCORING_WEIGHTS["severity"] * severity_raw
                    + SCORING_WEIGHTS["population"] * pop_norm
                    + SCORING_WEIGHTS["vulnerability"] * vulnerability_raw
                    + SCORING_WEIGHTS["access"] * access_raw
                ),
            ),
        )

        spread = abs(severity_raw - vulnerability_raw)
        confidence = max(78, min(97, round(94 - spread * 0.18)))
        water_depth = float(zone.get("waterDepthM", 0) or 0)

        reasons = [
            f"{zone.get('severity', 'Medium')} severity ({severity_raw}/100) with {water_depth:.1f} m simulated flood depth",
            f"{population:,} affected residents (normalised population factor {pop_norm}/100)",
            f"{zone.get('vulnerability', 'Moderate')} vulnerability ({vulnerability_raw}/100) and access difficulty ({access_raw}/100)",
        ]
        notes = str(zone.get("notes", "")).strip()
        if notes:
            reasons.append(notes)

        scored.append(
            {
                "id": str(zone.get("id", "")),
                "name": str(zone.get("name", "")),
                "shortName": str(zone.get("shortName", zone.get("name", ""))),
                "population": population,
                "severity": str(zone.get("severity", "Medium")),
                "vulnerability": str(zone.get("vulnerability", "Moderate")),
                "waterDepthM": water_depth,
                "score": score,
                "confidence": confidence,
                "factors": {
                    "severity": severity_raw,
                    "population": pop_norm,
                    "vulnerability": vulnerability_raw,
                    "access": access_raw,
                },
                "reasons": reasons,
                "_tie_severity": severity_raw,
            }
        )

    scored.sort(
        key=lambda item: (
            -item["score"],
            -item["_tie_severity"],
            -item["population"],
            item["id"],
        )
    )

    ranked: List[Dict[str, Any]] = []
    for idx, item in enumerate(scored, start=1):
        item.pop("_tie_severity", None)
        item["rank"] = idx
        ranked.append(item)

    return {
        "weights": dict(SCORING_WEIGHTS),
        "zones": ranked,
    }

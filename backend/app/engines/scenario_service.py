"""Scenario loading and immutable What-If mutation service (simulated data only)."""

import copy
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "flood_scenario.json"

SEVERITY_SCORE_DEFAULTS: Dict[str, int] = {
    "Critical": 92,
    "High": 80,
    "Medium": 56,
    "Low": 35,
}


class ScenarioNotFoundError(LookupError):
    """Raised when a requested scenario ID does not exist in the simulated dataset."""


class InvalidWhatIfChangeError(ValueError):
    """Raised when a requested What-If mutation references an invalid entity or value."""


def load_scenario_by_id(scenario_id: Optional[str] = None) -> Dict[str, Any]:
    """Load a simulated flood scenario by ID without mutating cached JSON files.

    Args:
        scenario_id: Optional scenario identifier. Defaults to the first scenario.

    Returns:
        Deep-copied scenario dictionary including `simulationNotice` and `isSimulated`.

    Raises:
        FileNotFoundError: If `flood_scenario.json` is missing.
        ScenarioNotFoundError: If `scenario_id` is provided but not found.
    """
    if not DATA_PATH.exists():
        raise FileNotFoundError("Simulated flood_scenario.json dataset is missing.")

    with DATA_PATH.open("r", encoding="utf-8") as fh:
        bundle = json.load(fh)

    scenarios = bundle.get("scenarios", [])
    if not scenarios:
        raise ScenarioNotFoundError("No scenarios found in dataset.")

    if scenario_id:
        match = next((s for s in scenarios if s.get("id") == scenario_id), None)
        if match is None:
            raise ScenarioNotFoundError(f"Scenario '{scenario_id}' not found.")
        selected = copy.deepcopy(match)
    else:
        selected = copy.deepcopy(scenarios[0])

    selected["simulationNotice"] = bundle.get(
        "simulationNotice",
        "Illustrative simulation values, not real disaster data",
    )
    selected["isSimulated"] = True
    return selected


def apply_whatif_changes(
    scenario: Dict[str, Any],
    changes: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[Dict[str, Any], List[str]]:
    """Apply What-If disruption changes to a deep copy of a scenario.

    Never mutates the input `scenario`.

    Supported change objects:
        - `{"type": "close_road", "roadId": "R2"}`
        - `{"type": "open_road", "roadId": "R8"}`
        - `{"type": "disable_warehouse", "warehouseId": "W2"}`
        - `{"type": "enable_warehouse", "warehouseId": "W2"}`
        - `{"type": "set_severity", "zoneId": "A", "severity": "Critical", "severityScore": 94}`
        - `{"type": "set_inventory", "warehouseId": "W1", "resource": "water", "amount": 120}`
        - `{"type": "adjust_inventory", "warehouseId": "W1", "resource": "water", "delta": -50}`
        - `{"type": "reduce_inventory_pct", "resource": "water", "pct": 20, "warehouseId": optional}`

    Args:
        scenario: Original scenario dictionary.
        changes: List of structured mutation dicts.

    Returns:
        Tuple of `(mutated_scenario_copy, list_of_applied_fact_strings)`.

    Raises:
        InvalidWhatIfChangeError: If a change type, target ID, or numeric value is invalid.
    """
    mutated = copy.deepcopy(scenario)
    road_map = {str(r.get("id", "")): r for r in (mutated.get("roads") or [])}
    wh_map = {str(w.get("id", "")): w for w in (mutated.get("warehouses") or [])}
    zone_map = {str(z.get("id", "")): z for z in (mutated.get("zones") or [])}
    applied_notes: List[str] = []

    for idx, change in enumerate(changes or []):
        if not isinstance(change, dict):
            raise InvalidWhatIfChangeError(f"Change at index {idx} must be an object.")
        ctype = str(change.get("type", "")).strip().lower()

        if ctype in ("close_road", "open_road"):
            rid = str(change.get("roadId") or change.get("road_id") or change.get("target") or "").strip()
            if rid not in road_map:
                raise InvalidWhatIfChangeError(f"Unknown roadId '{rid}' in change #{idx + 1}.")
            road_map[rid]["open"] = (ctype == "open_road")
            state = "opened" if ctype == "open_road" else "closed"
            applied_notes.append(f"Road {rid} ({road_map[rid].get('label', rid)}) {state}.")

        elif ctype in ("disable_warehouse", "enable_warehouse"):
            wid = str(change.get("warehouseId") or change.get("warehouse_id") or change.get("target") or "").strip()
            if wid not in wh_map:
                raise InvalidWhatIfChangeError(f"Unknown warehouseId '{wid}' in change #{idx + 1}.")
            wh_map[wid]["active"] = (ctype == "enable_warehouse")
            state = "enabled" if ctype == "enable_warehouse" else "disabled"
            applied_notes.append(f"Warehouse {wid} ({wh_map[wid].get('name', wid)}) {state}.")

        elif ctype == "set_severity":
            zid = str(change.get("zoneId") or change.get("zone_id") or change.get("target") or "").strip()
            if zid not in zone_map:
                raise InvalidWhatIfChangeError(f"Unknown zoneId '{zid}' in change #{idx + 1}.")
            severity = str(change.get("severity", "")).strip()
            if severity not in SEVERITY_SCORE_DEFAULTS:
                raise InvalidWhatIfChangeError(
                    f"Invalid severity '{severity}'. Must be one of {list(SEVERITY_SCORE_DEFAULTS.keys())}."
                )
            old_sev = zone_map[zid].get("severity")
            zone_map[zid]["severity"] = severity
            if change.get("severityScore") is not None:
                score_val = int(change["severityScore"])
                if not 0 <= score_val <= 100:
                    raise InvalidWhatIfChangeError("severityScore must be between 0 and 100.")
                zone_map[zid]["severityScore"] = score_val
            else:
                zone_map[zid]["severityScore"] = SEVERITY_SCORE_DEFAULTS[severity]
            if change.get("waterDepthM") is not None:
                zone_map[zid]["waterDepthM"] = max(0.0, float(change["waterDepthM"]))
            applied_notes.append(
                f"Zone {zid} severity changed from {old_sev} to {severity} (score {zone_map[zid]['severityScore']})."
            )

        elif ctype in ("set_inventory", "adjust_inventory"):
            wid = str(change.get("warehouseId") or change.get("warehouse_id") or change.get("target") or "").strip()
            if wid not in wh_map:
                raise InvalidWhatIfChangeError(f"Unknown warehouseId '{wid}' in change #{idx + 1}.")
            res = str(change.get("resource", "water")).strip().lower()
            if res not in ("water", "food", "medical"):
                raise InvalidWhatIfChangeError(f"Invalid resource '{res}'. Expected water, food, or medical.")
            stock = wh_map[wid].setdefault("stock", {"water": 0, "food": 0, "medical": 0})
            old_val = int(stock.get(res, 0))
            if ctype == "set_inventory":
                raw_amt = change.get("amount")
                if raw_amt is None or int(raw_amt) < 0:
                    raise InvalidWhatIfChangeError("set_inventory requires non-negative 'amount'.")
                new_val = int(raw_amt)
            else:
                if change.get("delta") is None:
                    raise InvalidWhatIfChangeError("adjust_inventory requires 'delta'.")
                new_val = max(0, old_val + int(change["delta"]))
            stock[res] = new_val
            applied_notes.append(f"Warehouse {wid} {res} stock adjusted from {old_val} to {new_val}.")

        elif ctype == "reduce_inventory_pct":
            res = str(change.get("resource", "water")).strip().lower()
            if res not in ("water", "food", "medical"):
                raise InvalidWhatIfChangeError(f"Invalid resource '{res}'.")
            pct = float(change.get("pct", 0))
            if not 0 <= pct <= 100:
                raise InvalidWhatIfChangeError("pct must be between 0 and 100.")
            target_wid = change.get("warehouseId") or change.get("warehouse_id")
            if target_wid is not None and str(target_wid) not in wh_map:
                raise InvalidWhatIfChangeError(f"Unknown warehouseId '{target_wid}'.")
            for wid, wh in wh_map.items():
                if target_wid and wid != str(target_wid):
                    continue
                if wh.get("active", False):
                    cur = max(0, int((wh.get("stock") or {}).get(res, 0)))
                    wh["stock"][res] = max(0, round(cur * (1.0 - pct / 100.0)))
            applied_notes.append(f"Reduced active {res} inventory by {pct:g}%.")

        else:
            raise InvalidWhatIfChangeError(
                f"Unsupported What-If change type '{ctype}' at index {idx}."
            )

    return mutated, applied_notes

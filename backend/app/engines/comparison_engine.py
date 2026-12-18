"""Deterministic plan comparison, scenario change detection, and diff-fact generation engine."""

from typing import Any, Dict, List, Optional


def detect_scenario_changes(
    baseline_plan: Optional[Dict[str, Any]],
    changes: Optional[List[Dict[str, Any]]] = None,
    mutated_scenario: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Deterministically list which scenario inputs changed and which baseline zone allocations are affected.

    Args:
        baseline_plan: Previous plan dictionary whose zones may be impacted.
        changes: List of structured What-If change dicts applied to the scenario.
        mutated_scenario: Resulting mutated scenario dict for context labels.

    Returns:
        Dictionary `{hasChanges, changedInputs, affectedZoneIds, affectedZones, summary}`.
    """
    change_list = list(changes or [])
    if not change_list:
        return {
            "hasChanges": False,
            "changedInputs": [],
            "affectedZoneIds": [],
            "affectedZones": [],
            "summary": "No scenario changes supplied.",
        }

    road_map = {str(r.get("id", "")): r for r in ((mutated_scenario or {}).get("roads") or [])}
    baseline_zones = (baseline_plan or {}).get("zones") or []

    changed_inputs: List[str] = []
    affected_map: Dict[str, List[str]] = {}

    def _flag_zone(zid: str, reason: str) -> None:
        affected_map.setdefault(zid, [])
        if reason not in affected_map[zid]:
            affected_map[zid].append(reason)

    for ch in change_list:
        ctype = str(ch.get("type", "")).strip().lower()
        if ctype in ("close_road", "open_road"):
            rid = str(ch.get("roadId") or ch.get("road_id") or ch.get("target") or "").strip()
            changed_inputs.append(f"{ctype}:{rid}")
            road_to = str((road_map.get(rid) or {}).get("to", ""))
            for bz in baseline_zones:
                if bz.get("primaryRoadId") == rid or bz.get("id") == road_to:
                    _flag_zone(str(bz["id"]), f"Route {rid} changed")
        elif ctype in ("disable_warehouse", "enable_warehouse"):
            wid = str(ch.get("warehouseId") or ch.get("warehouse_id") or ch.get("target") or "").strip()
            changed_inputs.append(f"{ctype}:{wid}")
            for bz in baseline_zones:
                if wid in (bz.get("usedWarehouses") or []) or wid in str(bz.get("warehouse", "")):
                    _flag_zone(str(bz["id"]), f"Warehouse {wid} status changed")
        elif ctype == "set_severity":
            zid = str(ch.get("zoneId") or ch.get("zone_id") or ch.get("target") or "").strip()
            sev = str(ch.get("severity", ""))
            changed_inputs.append(f"set_severity:{zid}={sev}")
            _flag_zone(zid, f"Severity set to {sev}")
        elif ctype in ("set_inventory", "adjust_inventory"):
            wid = str(ch.get("warehouseId") or ch.get("warehouse_id") or ch.get("target") or "").strip()
            res = str(ch.get("resource", "water"))
            changed_inputs.append(f"{ctype}:{wid}.{res}")
            for bz in baseline_zones:
                if wid in (bz.get("usedWarehouses") or []) or wid in str(bz.get("warehouse", "")):
                    _flag_zone(str(bz["id"]), f"Warehouse {wid} {res} stock adjusted")
        elif ctype == "reduce_inventory_pct":
            res = str(ch.get("resource", "water"))
            pct = ch.get("pct", 0)
            changed_inputs.append(f"reduce_inventory_pct:{res}-{pct}%")
            for bz in baseline_zones:
                _flag_zone(str(bz["id"]), f"Basin {res} reduced by {pct}%")

    affected_zones = [
        {"zoneId": zid, "reasons": reasons}
        for zid, reasons in affected_map.items()
    ]
    return {
        "hasChanges": True,
        "changedInputs": changed_inputs,
        "affectedZoneIds": sorted(affected_map.keys()),
        "affectedZones": affected_zones,
        "summary": (
            f"Detected {len(change_list)} change(s) ({', '.join(changed_inputs)}); "
            f"affected baseline zones: {', '.join(sorted(affected_map.keys())) or 're-evaluated basin-wide'}."
        ),
    }


def compare_plans(
    old_plan: Dict[str, Any],
    new_plan: Dict[str, Any],
    applied_changes: List[str] | None = None,
) -> Dict[str, Any]:
    """Compare an existing plan against a replanned What-If plan.

    Args:
        old_plan: Baseline plan dictionary.
        new_plan: Replanned What-If plan dictionary.
        applied_changes: Optional list of applied mutation descriptions.

    Returns:
        Dictionary with `diff` entries (`zoneId`, `zoneName`, `field`, `from`, `to`, `direction`),
        `facts` (concise deterministic statements for AI explanation), and `explanation`.
    """
    old_by_id = {str(z.get("id", "")): z for z in (old_plan.get("zones") or [])}
    diff: List[Dict[str, Any]] = []
    facts: List[str] = list(applied_changes or [])

    old_m = old_plan.get("metrics") or {}
    new_m = new_plan.get("metrics") or {}
    if old_m.get("warehouses") != new_m.get("warehouses"):
        facts.append(
            f"Active warehouses changed from {old_m.get('warehouses')} to {new_m.get('warehouses')}."
        )
    if old_m.get("waterInventory") != new_m.get("waterInventory"):
        facts.append(
            f"Total water inventory changed from {old_m.get('waterInventory')} to {new_m.get('waterInventory')} units (reserve {new_m.get('emergencyReserveWater')})."
        )
    if old_m.get("routes") != new_m.get("routes"):
        facts.append(
            f"Usable open corridors changed from {old_m.get('routes')} to {new_m.get('routes')}."
        )

    for nz in new_plan.get("zones") or []:
        zid = str(nz.get("id", ""))
        oz = old_by_id.get(zid)
        if not oz:
            continue

        if oz.get("rank") != nz.get("rank"):
            diff.append(
                {
                    "zoneId": zid,
                    "zoneName": nz.get("name", f"Zone {zid}"),
                    "field": "Priority Rank",
                    "from": f"#{oz.get('rank')}",
                    "to": f"#{nz.get('rank')}",
                    "direction": "up" if int(nz["rank"]) < int(oz["rank"]) else "down",
                }
            )
            facts.append(f"Zone {zid} priority rank shifted from #{oz.get('rank')} to #{nz.get('rank')}.")

        if oz.get("warehouse") != nz.get("warehouse"):
            diff.append(
                {
                    "zoneId": zid,
                    "zoneName": nz.get("name", f"Zone {zid}"),
                    "field": "Source Warehouse",
                    "from": oz.get("warehouse", "None"),
                    "to": nz.get("warehouse", "None"),
                    "direction": "down" if nz.get("warehouse") == "None" else "changed",
                }
            )
            facts.append(
                f"Zone {zid} supply source changed from {oz.get('warehouse', 'None')} to {nz.get('warehouse', 'None')}."
            )

        old_water = int((oz.get("allocated") or {}).get("water", 0) or 0)
        new_water = int((nz.get("allocated") or {}).get("water", 0) or 0)
        if old_water != new_water:
            diff.append(
                {
                    "zoneId": zid,
                    "zoneName": nz.get("name", f"Zone {zid}"),
                    "field": "Allocated Water (units)",
                    "from": old_water,
                    "to": new_water,
                    "direction": "up" if new_water > old_water else "down",
                }
            )
            facts.append(f"Zone {zid} water allocation changed from {old_water} to {new_water} units.")

        old_eta = oz.get("etaMinutes")
        new_eta = nz.get("etaMinutes")
        if old_eta != new_eta:
            diff.append(
                {
                    "zoneId": zid,
                    "zoneName": nz.get("name", f"Zone {zid}"),
                    "field": "Route ETA (min)",
                    "from": f"{old_eta} min" if old_eta is not None else "Inaccessible",
                    "to": f"{new_eta} min" if new_eta is not None else "Inaccessible",
                    "direction": (
                        "down"
                        if new_eta is None or (old_eta is not None and new_eta > old_eta)
                        else "up"
                    ),
                }
            )

    inaccessible = new_plan.get("inaccessibleZones") or []
    if inaccessible:
        facts.append(f"Inaccessible zone(s) with 0 road dispatch: {', '.join(inaccessible)}.")

    if not facts:
        facts.append("No plan differences detected between baseline and replanned parameters.")

    return {
        "diff": diff,
        "facts": facts,
        "explanation": " ".join(facts),
    }

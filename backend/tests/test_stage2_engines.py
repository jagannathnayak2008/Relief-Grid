import copy
import pytest

from app.engines import (
    InvalidWhatIfChangeError,
    ScenarioNotFoundError,
    allocate_relief_resources,
    apply_whatif_changes,
    build_plan,
    calculate_fairness,
    calculate_resource_demand,
    calculate_zone_priorities,
    compare_plans,
    find_available_routes,
    load_scenario_by_id,
    verify_relief_plan,
)


def test_scenario_service_loads_and_deep_copies_without_mutating():
    baseline = load_scenario_by_id("scn-kestrel-flood-01")
    snapshot = copy.deepcopy(baseline)

    mutated, notes = apply_whatif_changes(
        baseline,
        [
            {"type": "close_road", "roadId": "R2"},
            {"type": "disable_warehouse", "warehouseId": "W2"},
            {"type": "set_severity", "zoneId": "A", "severity": "Critical"},
            {"type": "adjust_inventory", "warehouseId": "W1", "resource": "water", "delta": -40},
        ],
    )
    assert baseline == snapshot
    assert len(notes) == 4
    assert next(r for r in mutated["roads"] if r["id"] == "R2")["open"] is False
    assert next(w for w in mutated["warehouses"] if w["id"] == "W2")["active"] is False
    assert next(w for w in mutated["warehouses"] if w["id"] == "W1")["stock"]["water"] == 160

    with pytest.raises(ScenarioNotFoundError):
        load_scenario_by_id("non-existent")

    with pytest.raises(InvalidWhatIfChangeError):
        apply_whatif_changes(baseline, [{"type": "close_road", "roadId": "R999"}])


def test_scoring_engine_weights_and_rank():
    scenario = load_scenario_by_id("scn-kestrel-flood-01")
    res = calculate_zone_priorities(scenario["zones"])
    assert res["weights"] == {
        "severity": 0.40,
        "population": 0.30,
        "vulnerability": 0.20,
        "access": 0.10,
    }
    assert [z["id"] for z in res["zones"]] == ["C", "E", "A", "D", "B"]
    assert [z["rank"] for z in res["zones"]] == [1, 2, 3, 4, 5]
    assert all(set(z["factors"].keys()) == {"severity", "population", "vulnerability", "access"} for z in res["zones"])


def test_demand_engine_illustrative_rates_and_zero_pop():
    scenario = load_scenario_by_id("scn-kestrel-flood-01")
    res = calculate_resource_demand(scenario["zones"], days=2)
    assert res["isIllustrative"] is True
    assert res["byZone"]["C"]["water"] > res["byZone"]["B"]["water"]
    assert res["totals"]["water"] == sum(v["water"] for v in res["byZone"].values())

    zero_res = calculate_resource_demand(
        [{"id": "Z0", "population": 0, "severity": "High"}]
    )
    assert zero_res["byZone"]["Z0"] == {"water": 0, "food": 0, "medical": 0}


def test_logistics_engine_open_roads_only_and_inaccessible_flag():
    scenario = load_scenario_by_id("scn-kestrel-flood-01")
    mutated, _ = apply_whatif_changes(
        scenario,
        [{"type": "disable_warehouse", "warehouseId": "W2"}],
    )
    routes = find_available_routes(mutated["zones"], mutated["warehouses"], mutated["roads"])
    assert routes["byZone"]["C"]["primaryRoadId"] == "R6"
    assert routes["byZone"]["C"]["primaryWarehouse"] == "W1"
    assert routes["byZone"]["B"]["routeOpen"] is False
    assert "B" in routes["inaccessibleZones"]


def test_allocation_engine_priority_order_stock_cap_and_reserve():
    scenario = load_scenario_by_id("scn-kestrel-flood-01")
    priorities = calculate_zone_priorities(scenario["zones"])
    demand = calculate_resource_demand(scenario["zones"])
    routes = find_available_routes(scenario["zones"], scenario["warehouses"], scenario["roads"])
    alloc = allocate_relief_resources(
        priorities["zones"],
        demand["byZone"],
        scenario["warehouses"],
        routes["byZone"],
    )
    metrics = alloc["metrics"]
    assert metrics["emergencyReserveWater"] >= 20
    assert metrics["totalAllocatedWater"] <= metrics["waterInventory"] - metrics["emergencyReserveWater"]

    wh_stock = {w["id"]: w["stock"] for w in scenario["warehouses"]}
    for wid, usage in alloc["warehouseUsage"].items():
        for res_name in ("water", "food", "medical"):
            assert usage[res_name] <= wh_stock[wid][res_name]


def test_fairness_engine_coverage_and_underserved_flag():
    sample_zones = [
        {"id": "C", "need": {"water": 100, "food": 100, "medical": 50}, "allocated": {"water": 100, "food": 100, "medical": 50}, "routeOpen": True},
        {"id": "B", "need": {"water": 100, "food": 100, "medical": 50}, "allocated": {"water": 0, "food": 0, "medical": 0}, "routeOpen": False},
    ]
    fairness = calculate_fairness(sample_zones)
    assert fairness["minCoverage"] == 0.0
    assert fairness["maxCoverage"] == 1.0
    assert fairness["gap"] == 1.0
    assert [u["zoneId"] for u in fairness["underServedZones"]] == ["B"]


def test_verification_engine_passes_baseline_and_catches_violations():
    scenario = load_scenario_by_id("scn-kestrel-flood-01")
    bundle = build_plan(scenario)
    assert bundle["verification"]["passed"] is True
    assert len(bundle["verification"]["checks"]) == 5

    # Force a reserve violation + closed road
    bad_zones = copy.deepcopy(bundle["plan"]["zones"])
    bad_zones[0]["allocated"]["water"] += 200
    bad_zones[0]["primaryRoadId"] = "R8"
    verdict = verify_relief_plan(
        plan_zones=bad_zones,
        warehouses=scenario["warehouses"],
        roads=scenario["roads"],
        metrics=bundle["plan"]["metrics"],
    )
    assert verdict["passed"] is False
    failed_names = {c["name"] for c in verdict["checks"] if not c["passed"]}
    assert "emergency_reserve_kept" in failed_names
    assert "no_closed_roads_used" in failed_names


def test_comparison_engine_and_surge_scenario_differ():
    baseline_scn = load_scenario_by_id("scn-kestrel-flood-01")
    surge_scn = load_scenario_by_id("scn-kestrel-surge-02")

    plan_base = build_plan(baseline_scn)["plan"]
    plan_surge = build_plan(surge_scn)["plan"]

    assert plan_base["zones"][0]["warehouse"] != plan_surge["zones"][0]["warehouse"]
    comp = compare_plans(plan_base, plan_surge)
    assert len(comp["diff"]) > 0
    assert len(comp["facts"]) > 0


def test_edge_cases_all_roads_closed_and_zero_stock():
    scenario = load_scenario_by_id("scn-kestrel-flood-01")

    # All roads closed
    all_closed, _ = apply_whatif_changes(
        scenario,
        [{"type": "close_road", "roadId": r["id"]} for r in scenario["roads"]],
    )
    closed_bundle = build_plan(all_closed)
    assert closed_bundle["plan"]["metrics"]["totalAllocatedWater"] == 0
    assert len(closed_bundle["plan"]["inaccessibleZones"]) == 5
    # Critical zone coverage is 0% -> verification flags critical_zones_minimum_coverage failure
    assert closed_bundle["verification"]["passed"] is False
    crit_check = next(
        c for c in closed_bundle["verification"]["checks"]
        if c["name"] == "critical_zones_minimum_coverage"
    )
    assert crit_check["passed"] is False

    # Zero stock
    zero_stock_changes = [
        {"type": "set_inventory", "warehouseId": w["id"], "resource": res, "amount": 0}
        for w in scenario["warehouses"]
        for res in ("water", "food", "medical")
    ]
    zero_scn, _ = apply_whatif_changes(scenario, zero_stock_changes)
    zero_bundle = build_plan(zero_scn)
    assert zero_bundle["plan"]["metrics"]["totalAllocatedWater"] == 0
    assert zero_bundle["plan"]["metrics"]["emergencyReserveWater"] == 0
    assert zero_bundle["verification"]["passed"] is False

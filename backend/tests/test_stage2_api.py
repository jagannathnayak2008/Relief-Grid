from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_openapi_docs_include_plan_and_whatif():
    schema_resp = client.get("/openapi.json")
    assert schema_resp.status_code == 200
    paths = schema_resp.json()["paths"]
    assert "/api/plan" in paths
    assert "/api/whatif" in paths

    docs_resp = client.get("/docs")
    assert docs_resp.status_code == 200


def test_post_plan_end_to_end():
    response = client.post(
        "/api/plan",
        json={"scenario_id": "scn-kestrel-flood-01", "goal": "Prepare a relief plan for the Lower Delta flood"},
    )
    assert response.status_code == 200
    data = response.json()

    assert set(["plan", "priorities", "demand", "allocation", "routes", "fairness", "verification"]).issubset(
        data.keys()
    )
    plan = data["plan"]
    assert plan["scenarioId"] == "scn-kestrel-flood-01"
    assert plan["isSimulated"] is True
    assert plan["aiUsed"] is False
    assert [z["id"] for z in plan["zones"]] == ["C", "E", "A", "D", "B"]
    assert data["verification"]["passed"] is True
    assert plan["metrics"]["totalAllocatedWater"] <= (
        plan["metrics"]["waterInventory"] - plan["metrics"]["emergencyReserveWater"]
    )


def test_post_plan_surge_produces_different_plan():
    base = client.post("/api/plan", json={"scenario_id": "scn-kestrel-flood-01"}).json()
    surge = client.post("/api/plan", json={"scenario_id": "scn-kestrel-surge-02"}).json()

    assert surge["plan"]["scenarioId"] == "scn-kestrel-surge-02"
    assert base["plan"]["metrics"]["warehouses"] == 3
    assert surge["plan"]["metrics"]["warehouses"] == 2
    assert "B" in surge["plan"]["inaccessibleZones"]


def test_post_whatif_close_road_and_disable_warehouse():
    response = client.post(
        "/api/whatif",
        json={
            "scenario_id": "scn-kestrel-flood-01",
            "changes": [
                {"type": "close_road", "roadId": "R2"},
                {"type": "disable_warehouse", "warehouseId": "W2"},
            ],
        },
    )
    assert response.status_code == 200
    data = response.json()

    assert set(["oldPlan", "newPlan", "diff", "facts", "verification"]).issubset(data.keys())
    assert data["verification"]["passed"] is True
    assert data["newPlan"]["metrics"]["warehouses"] == 2
    assert len(data["diff"]) > 0
    assert len(data["facts"]) > 0

    zone_c = next(z for z in data["newPlan"]["zones"] if z["id"] == "C")
    assert zone_c["primaryRoadId"] == "R6"
    assert zone_c["warehouse"] == "W1"


def test_post_plan_and_whatif_4xx_validation_errors():
    r_not_found = client.post("/api/plan", json={"scenario_id": "unknown-scn"})
    assert r_not_found.status_code == 404

    r_bad_change = client.post(
        "/api/whatif",
        json={
            "scenario_id": "scn-kestrel-flood-01",
            "changes": [{"type": "close_road", "roadId": "NO_SUCH_ROAD"}],
        },
    )
    assert r_bad_change.status_code == 400

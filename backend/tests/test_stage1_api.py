from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "ReliefGrid API"
    assert data["simulationMode"] is True
    assert "timestamp" in data
    assert "supabaseConfigured" in data
    assert "geminiConfigured" in data


def test_scenario_default_endpoint():
    response = client.get("/api/scenario")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == "scn-kestrel-flood-01"
    assert data["isSimulated"] is True
    assert "simulationNotice" in data
    assert len(data["zones"]) == 5
    assert len(data["warehouses"]) == 3
    assert len(data["roads"]) == 8
    assert len(data["availableScenarios"]) >= 2


def test_scenario_by_id_endpoint():
    response = client.get("/api/scenario?scenario_id=scn-kestrel-surge-02")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == "scn-kestrel-surge-02"
    w2 = next(w for w in data["warehouses"] if w["id"] == "W2")
    assert w2["active"] is False


def test_scenario_not_found():
    response = client.get("/api/scenario?scenario_id=non-existent-id")
    assert response.status_code == 404

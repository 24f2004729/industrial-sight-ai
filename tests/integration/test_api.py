"""Integration tests for the REST API endpoints and security path boundaries."""

import pytest
from starlette.testclient import TestClient
from app.api import app


@pytest.fixture
def client():
    return TestClient(app)


def test_api_health_live(client):
    res = client.get("/api/v1/health/live")
    assert res.status_code == 200
    assert res.json()["status"] == "alive"


def test_api_health_ready(client):
    res = client.get("/api/v1/health/ready")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ready"
    assert data["controller"]["ready"] is True
    assert data["storage"]["database_connected"] is True


def test_api_session_lifecycle(client):
    res = client.post("/api/v1/sessions", json={"mode": "dry_run", "source": "file"})
    assert res.status_code == 200
    sess_id = res.json()["session_id"]
    assert sess_id.startswith("sess-")

    stop_res = client.post(f"/api/v1/sessions/{sess_id}/stop")
    assert stop_res.status_code == 200
    assert stop_res.json()["status"] == "STOPPED"


def test_api_inspect_normal_image(client):
    payload = {
        "source": {"type": "file", "path": "samples/sample_normal.png"},
        "mode": "simulation",
    }
    res = client.post("/api/v1/inspections", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["prediction"]["label"] == "normal"
    assert data["decision"]["value"] == "PASS"
    assert data["action"]["status"] == "EXECUTED"

    # Fetch by inspection ID
    insp_id = data["inspection_id"]
    get_res = client.get(f"/api/v1/inspections/{insp_id}")
    assert get_res.status_code == 200
    assert get_res.json()["id"] == insp_id


def test_api_path_traversal_prevention(client):
    """Attempting path traversal outside workspace must return 403 Forbidden."""
    payload = {
        "source": {"type": "file", "path": "../../../../Windows/System32/drivers/etc/hosts"},
        "mode": "dry_run",
    }
    res = client.post("/api/v1/inspections", json=payload)
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "PATH_ACCESS_DENIED"


def test_api_metrics_endpoint(client):
    res = client.get("/api/v1/metrics")
    assert res.status_code == 200
    data = res.json()
    assert "total_inspections" in data
    assert "latency_ms" in data
    assert "system_resources" in data

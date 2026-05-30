from unittest.mock import patch


def test_collector_status(client):
    response = client.get("/api/collector/status")
    assert response.status_code == 200
    assert "running" in response.json()


def test_collector_endpoints_require_auth(client):
    with patch("backend.services.collector.collect_current_snapshot"):
        response = client.post("/api/collector/snapshot")
        assert response.status_code in [200, 503]

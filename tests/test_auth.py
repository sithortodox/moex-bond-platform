import os
import asyncio


def test_auth_module_no_key():
    from backend.auth import verify_api_key

    result = asyncio.run(verify_api_key(None))
    assert result is None


def test_health_no_auth(client):
    response = client.get("/health")
    assert response.status_code == 200

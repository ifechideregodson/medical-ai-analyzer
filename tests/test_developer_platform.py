from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_developer_can_register_issue_list_and_revoke_own_key():
    suffix = uuid4().hex
    register = client.post(
        "/api/v1/developers/auth/register",
        json={
            "workspace_name": f"SDK Test {suffix[:8]}",
            "email": f"{suffix}@example.test",
            "full_name": "SDK Test Developer",
            "password": "test-password-strong",
        },
    )
    assert register.status_code == 200
    auth = register.json()
    token = auth["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    created = client.post(
        "/api/v1/developers/api-keys",
        headers=headers,
        json={"name": "Integration test"},
    )
    assert created.status_code == 200
    key_data = created.json()
    assert key_data["api_key"]
    assert key_data["api_key"].startswith("medai_dev_")
    assert "never displayed again" in key_data["warning"]

    listed = client.get("/api/v1/developers/api-keys", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["key_prefix"] == key_data["key_prefix"]

    verified = client.get(
        "/api/v1/api-keys/verify",
        headers={"X-API-Key": key_data["api_key"]},
    )
    assert verified.status_code == 200

    revoked = client.delete(
        f"/api/v1/developers/api-keys/{listed.json()[0]['id']}",
        headers=headers,
    )
    assert revoked.status_code == 200

    rejected = client.get(
        "/api/v1/api-keys/verify",
        headers={"X-API-Key": key_data["api_key"]},
    )
    assert rejected.status_code == 401


def test_developer_key_management_requires_developer_session():
    response = client.get("/api/v1/developers/api-keys")
    assert response.status_code == 401

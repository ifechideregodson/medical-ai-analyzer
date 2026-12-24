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
            "email": f"{suffix}@example.com",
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


def _register_workspace(client, label: str) -> tuple[dict, dict]:
    suffix = uuid4().hex
    response = client.post(
        "/api/v1/developers/auth/register",
        json={
            "workspace_name": f"{label} {suffix[:8]}",
            "email": f"{suffix}@example.com",
            "full_name": f"{label} Developer",
            "password": "test-password-strong",
        },
    )
    assert response.status_code == 200
    data = response.json()
    return data, {"Authorization": f"Bearer {data['access_token']}"}


def test_developer_workspaces_cannot_list_or_revoke_each_others_keys():
    owner, owner_headers = _register_workspace(client, "Owner")
    outsider, outsider_headers = _register_workspace(client, "Outsider")

    created = client.post(
        "/api/v1/developers/api-keys",
        headers=owner_headers,
        json={"name": "Private workspace key"},
    )
    assert created.status_code == 200

    outsider_list = client.get(
        "/api/v1/developers/api-keys",
        headers=outsider_headers,
    )
    assert outsider_list.status_code == 200
    assert outsider_list.json() == []

    key_id = client.get(
        "/api/v1/developers/api-keys",
        headers=owner_headers,
    ).json()[0]["id"]
    outsider_revoke = client.delete(
        f"/api/v1/developers/api-keys/{key_id}",
        headers=outsider_headers,
    )
    assert outsider_revoke.status_code == 404

    owner_list = client.get(
        "/api/v1/developers/api-keys",
        headers=owner_headers,
    )
    assert owner_list.status_code == 200
    assert owner_list.json()[0]["is_active"] is True


def test_clinical_style_jwt_cannot_authenticate_as_developer():
    from jose import jwt

    from app.config import settings

    clinical_style_token = jwt.encode(
        {"sub": "123", "role": "admin"},
        settings.secret_key,
        algorithm="HS256",
    )
    response = client.get(
        "/api/v1/developers/me",
        headers={"Authorization": f"Bearer {clinical_style_token}"},
    )
    assert response.status_code == 401


def test_developer_key_scope_is_enforced():
    from fastapi import HTTPException

    from app.services.api_keys import require_api_key_scope
    from app.services.developer_platform import DeveloperAPIKey, SessionLocal

    auth, headers = _register_workspace(client, "Scope")
    created = client.post(
        "/api/v1/developers/api-keys",
        headers=headers,
        json={"name": "Restricted key"},
    )
    assert created.status_code == 200
    raw_key = created.json()["api_key"]

    with SessionLocal() as db:
        record = db.query(DeveloperAPIKey).filter_by(key_prefix=created.json()["key_prefix"]).one()
        record.scopes = []
        db.commit()

    try:
        require_api_key_scope(raw_key, "inference:predict")
        assert False, "A key without the required scope must be rejected"
    except HTTPException as exc:
        assert exc.status_code == 403


def test_developer_key_rejects_unknown_scope():
    _, headers = _register_workspace(client, "Invalid Scope")
    response = client.post(
        "/api/v1/developers/api-keys",
        headers=headers,
        json={"name": "Invalid scope key", "scopes": ["clinical:records:read"]},
    )
    assert response.status_code == 400

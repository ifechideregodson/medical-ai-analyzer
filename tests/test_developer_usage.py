from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.services.developer_usage import (
    get_developer_usage,
    record_developer_api_usage,
    reserve_developer_api_usage,
)

client = TestClient(app)


def _developer_key(label: str) -> tuple[str, dict]:
    suffix = uuid4().hex
    registered = client.post(
        "/api/v1/developers/auth/register",
        json={
            "workspace_name": f"{label} {suffix[:8]}",
            "email": f"{suffix}@example.com",
            "full_name": f"{label} Developer",
            "password": "test-password-strong",
        },
    )
    assert registered.status_code == 200
    token = registered.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post(
        "/api/v1/developers/api-keys",
        headers=headers,
        json={"name": f"{label} test key"},
    )
    assert created.status_code == 200
    return created.json()["api_key"], headers


def test_usage_is_recorded_and_isolated_by_workspace():
    owner_key, owner_headers = _developer_key("Usage Owner")
    _, other_headers = _developer_key("Usage Other")

    first = reserve_developer_api_usage(owner_key)
    record_developer_api_usage(owner_key, "/api/v1/predict", "xray", 200, 125, first)
    second = reserve_developer_api_usage(owner_key)
    record_developer_api_usage(owner_key, "/api/v1/predict", "skin", 400, 42, second)

    owner_usage = client.get("/api/v1/developers/usage", headers=owner_headers)
    other_usage = client.get("/api/v1/developers/usage", headers=other_headers)

    assert owner_usage.status_code == 200
    assert owner_usage.json()["month_to_date_requests"] == 2
    assert owner_usage.json()["last_30_days_requests"] == 2
    assert owner_usage.json()["by_api_key"][0]["requests"] == 2
    assert other_usage.status_code == 200
    assert other_usage.json()["month_to_date_requests"] == 0


def test_monthly_quota_is_disabled_by_default(monkeypatch):
    key, _ = _developer_key("Unlimited")
    monkeypatch.setattr(settings, "developer_monthly_request_limit", 0)
    assert reserve_developer_api_usage(key) is not None


def test_monthly_quota_blocks_after_configured_limit(monkeypatch):
    key, _ = _developer_key("Quota")
    monkeypatch.setattr(settings, "developer_monthly_request_limit", 1)
    reservation = reserve_developer_api_usage(key)
    record_developer_api_usage(key, "/api/v1/predict", "xray", 200, 100, reservation)

    with pytest.raises(HTTPException) as raised:
        reserve_developer_api_usage(key)
    assert raised.value.status_code == 429
    assert raised.value.headers["Retry-After"] == "3600"

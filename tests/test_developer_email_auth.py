from urllib.parse import urlparse, parse_qs
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.services import developer_platform

client = TestClient(app)


def _token_from_url(url: str) -> str:
    return parse_qs(urlparse(url).query)["token"][0]


def test_registration_requires_email_verification_and_password_reset_is_single_use(monkeypatch):
    sent = []
    monkeypatch.setattr(
        developer_platform,
        "send_developer_email",
        lambda *args, **kwargs: sent.append(args),
    )
    email = f"{uuid4().hex}@example.com"
    password = "initial-strong-password"

    registered = client.post(
        "/api/v1/developers/auth/register",
        json={
            "workspace_name": "Verification Test",
            "email": email,
            "full_name": "Verification Developer",
            "password": password,
        },
    )
    assert registered.status_code == 202
    assert "verification email" in registered.json()["message"]
    assert len(sent) == 1

    blocked = client.post(
        "/api/v1/developers/auth/login",
        json={"email": email, "password": password},
    )
    assert blocked.status_code == 403

    verification_token = _token_from_url(sent[-1][5])
    verified = client.post(
        "/api/v1/developers/auth/verify-email",
        json={"token": verification_token},
    )
    assert verified.status_code == 200
    reused_verification = client.post("/api/v1/developers/auth/verify-email", json={"token": verification_token})
    assert reused_verification.status_code == 400

    login = client.post(
        "/api/v1/developers/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    previous_session = login.json()["access_token"]

    forgot = client.post(
        "/api/v1/developers/auth/forgot-password",
        json={"email": email},
    )
    assert forgot.status_code == 200
    reset_token = _token_from_url(sent[-1][5])

    changed = client.post(
        "/api/v1/developers/auth/reset-password",
        json={"token": reset_token, "new_password": "new-strong-password"},
    )
    assert changed.status_code == 200

    reused = client.post(
        "/api/v1/developers/auth/reset-password",
        json={"token": reset_token, "new_password": "another-strong-password"},
    )
    assert reused.status_code == 400

    old_login = client.post(
        "/api/v1/developers/auth/login",
        json={"email": email, "password": password},
    )
    new_login = client.post(
        "/api/v1/developers/auth/login",
        json={"email": email, "password": "new-strong-password"},
    )
    assert old_login.status_code == 401
    assert new_login.status_code == 200
    old_session = client.get("/api/v1/developers/me", headers={"Authorization": f"Bearer {previous_session}"})
    assert old_session.status_code == 401


def test_forgot_password_response_does_not_reveal_unknown_accounts():
    response = client.post(
        "/api/v1/developers/auth/forgot-password",
        json={"email": f"{uuid4().hex}@example.com"},
    )
    assert response.status_code == 200
    assert "If an eligible account exists" in response.json()["message"]

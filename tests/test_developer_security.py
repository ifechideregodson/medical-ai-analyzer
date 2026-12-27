import pytest
from fastapi import HTTPException

from app.config import settings
from app.services import developer_security


class FakeRedis:
    def __init__(self):
        self.values = {}
        self.expirations = {}

    def incr(self, key):
        self.values[key] = self.values.get(key, 0) + 1
        return self.values[key]

    def expire(self, key, seconds):
        self.expirations[key] = seconds
        return True


def test_registration_rate_limit_is_applied_per_client(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(developer_security.redis.Redis, "from_url", lambda *args, **kwargs: fake)
    monkeypatch.setattr(settings, "developer_registration_limit_per_hour", 2)

    developer_security.enforce_developer_auth_rate_limit("register", "203.0.113.10")
    developer_security.enforce_developer_auth_rate_limit("register", "203.0.113.10")
    with pytest.raises(HTTPException) as raised:
        developer_security.enforce_developer_auth_rate_limit("register", "203.0.113.10")

    assert raised.value.status_code == 429
    assert raised.value.headers["Retry-After"] == "3600"
    assert all("203.0.113.10" not in key for key in fake.values)
    assert list(fake.expirations.values()) == [3600]


def test_login_rate_limit_uses_separate_short_window(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(developer_security.redis.Redis, "from_url", lambda *args, **kwargs: fake)
    monkeypatch.setattr(settings, "developer_login_attempts_per_15_minutes", 1)

    developer_security.enforce_developer_auth_rate_limit("login", "198.51.100.4")
    with pytest.raises(HTTPException) as raised:
        developer_security.enforce_developer_auth_rate_limit("login", "198.51.100.4")

    assert raised.value.status_code == 429
    assert raised.value.headers["Retry-After"] == "900"
    assert list(fake.expirations.values()) == [900]


def test_production_fails_closed_when_redis_is_unavailable(monkeypatch):
    def unavailable(*args, **kwargs):
        raise ConnectionError("redis unavailable")

    monkeypatch.setattr(developer_security.redis.Redis, "from_url", unavailable)
    monkeypatch.setattr(settings, "environment", "production")

    with pytest.raises(HTTPException) as raised:
        developer_security.enforce_developer_auth_rate_limit("login", "192.0.2.8")

    assert raised.value.status_code == 503
    assert raised.value.headers["Retry-After"] == "60"


def test_development_can_run_without_redis(monkeypatch):
    def unavailable(*args, **kwargs):
        raise ConnectionError("redis unavailable")

    monkeypatch.setattr(developer_security.redis.Redis, "from_url", unavailable)
    monkeypatch.setattr(settings, "environment", "development")

    developer_security.enforce_developer_auth_rate_limit("register", "192.0.2.9")

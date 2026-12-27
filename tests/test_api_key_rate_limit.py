from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.config import settings
from app.services import api_keys


class FakeRedis:
    def __init__(self):
        self.count = 0
        self.expirations = {}

    def incr(self, key):
        self.count += 1
        return self.count

    def expire(self, key, seconds):
        self.expirations[key] = seconds


def install_fake_redis(monkeypatch, client):
    redis_module = SimpleNamespace(
        Redis=SimpleNamespace(from_url=lambda *args, **kwargs: client)
    )
    monkeypatch.setitem(__import__("sys").modules, "redis", redis_module)


def test_rate_limit_uses_configured_default(monkeypatch):
    client = FakeRedis()
    install_fake_redis(monkeypatch, client)
    monkeypatch.setattr(settings, "api_rate_limit_per_minute", 2)

    api_keys.check_rate_limit("developer-secret")
    api_keys.check_rate_limit("developer-secret")

    with pytest.raises(HTTPException) as exc:
        api_keys.check_rate_limit("developer-secret")

    assert exc.value.status_code == 429
    assert exc.value.headers["Retry-After"] == "60"
    assert "Maximum 2 requests per minute" in exc.value.detail
    assert list(client.expirations.values()) == [60]


def test_rate_limit_allows_explicit_override(monkeypatch):
    client = FakeRedis()
    install_fake_redis(monkeypatch, client)
    monkeypatch.setattr(settings, "api_rate_limit_per_minute", 100)

    api_keys.check_rate_limit("developer-secret", limit=1)

    with pytest.raises(HTTPException) as exc:
        api_keys.check_rate_limit("developer-secret", limit=1)

    assert exc.value.status_code == 429
    assert "Maximum 1 requests per minute" in exc.value.detail

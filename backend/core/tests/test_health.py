"""Day 13: GET /api/health/ (core/health.py)."""

import pytest
from django.db import OperationalError
from redis.exceptions import ConnectionError as RedisConnectionError
from rest_framework.throttling import SimpleRateThrottle

from core import health

URL = "/api/health/"


class FakeRedis:
    def __init__(self, error=None):
        self.error = error

    def ping(self):
        if self.error:
            raise self.error
        return True


@pytest.mark.django_db
class TestHealth:
    def test_healthy_database_and_no_redis_configured(self, api_client):
        """Tests use the in-memory cache, like the live site without Redis: "skipped" is fine."""
        response = api_client.get(URL)
        assert response.status_code == 200
        assert response.data["status"] == "ok"
        assert response.data["checks"]["database"]["status"] == "ok"
        assert response.data["checks"]["database"]["ms"] >= 0
        assert response.data["checks"]["redis"] == {"status": "skipped"}
        assert response["Cache-Control"] == "no-store"

    def test_healthy_redis(self, api_client, monkeypatch):
        monkeypatch.setattr(health, "redis_client", lambda: FakeRedis())
        response = api_client.get(URL)
        assert response.status_code == 200
        assert response.data["checks"]["redis"]["status"] == "ok"

    def test_redis_down_is_503_and_names_only_the_error_type(self, api_client, monkeypatch, caplog):
        error = RedisConnectionError("Error 111 connecting to redis.internal:6379")
        monkeypatch.setattr(health, "redis_client", lambda: FakeRedis(error))

        response = api_client.get(URL)

        assert response.status_code == 503
        assert response.data["status"] == "unhealthy"
        assert response.data["checks"]["redis"] == {"status": "error", "error": "ConnectionError"}
        assert "redis.internal" not in response.content.decode()  # no host names to the public
        assert "redis.internal" in caplog.text  # but the details are in the logs

    def test_database_down_is_503(self, api_client, monkeypatch):
        def broken():
            raise OperationalError("could not connect to server")

        monkeypatch.setattr(health, "check_database", broken)
        response = api_client.get(URL)
        assert response.status_code == 503
        assert response.data["checks"]["database"] == {
            "status": "error",
            "error": "OperationalError",
        }

    def test_needs_no_login_and_is_not_throttled(self, api_client, monkeypatch):
        # monkeypatch, not settings: DRF copies the rates onto the class at import time
        # (see core/tests/test_throttling.py). With "anon": "2/min", a throttled view would
        # answer 429 on the third call.
        rates = {**SimpleRateThrottle.THROTTLE_RATES, "anon": "2/min"}
        monkeypatch.setattr(SimpleRateThrottle, "THROTTLE_RATES", rates)
        assert api_client.get("/api/cities/").status_code == 200  # control: this one is limited
        assert api_client.get("/api/cities/").status_code == 200
        assert api_client.get("/api/cities/").status_code == 429
        statuses = {api_client.get(URL).status_code for _ in range(5)}
        assert statuses == {200}

    def test_runs_no_session_or_user_queries(self, api_client, django_assert_num_queries):
        with django_assert_num_queries(1):  # just SELECT 1
            api_client.get(URL)


def test_redis_client_is_none_without_a_redis_cache():
    assert health.redis_client() is None


def test_redis_client_is_found_when_the_cache_is_redis(settings):
    """Regression (found in the live check): the check must look at the real backend, not at
    django.core.cache.cache, which is a proxy and never "is" a RedisCache."""
    settings.CACHES = {
        "default": {
            "BACKEND": "core.cache.ResilientRedisCache",
            "LOCATION": "redis://127.0.0.1:1/0",  # nothing is contacted until a command is sent
        }
    }
    assert health.redis_client() is not None

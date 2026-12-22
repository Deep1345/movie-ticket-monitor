"""GET /api/health/: is the backend able to do its job right now?

    200 {"status": "ok", "checks": {"database": {"status": "ok", "ms": 1.4},
                                    "redis": {"status": "ok", "ms": 0.6}}}
    503 {"status": "unhealthy",
         "checks": {"database": {"status": "error", "error": "OperationalError"}, ...}}

Who calls it: Render (healthCheckPath in render.yaml) before sending traffic to a new deploy and
regularly afterwards, and uptime monitors. They only look at the status code. 503 ("service
unavailable") tells them: don't send users here.

Each check:
- database: "SELECT 1" on PostgreSQL. Without the database, nothing works.
- redis: PING, if a Redis cache is configured. "skipped" when it isn't (the live site has no
  Redis yet). Note: the site *survives* Redis going down (core/cache.py falls back), but a health
  check should still say so, or nobody would notice.

The response names only the kind of error (e.g. "ConnectionError"). The full message can contain
host names or addresses, so it goes to the logs, not to whoever calls this public URL.
"""

import logging
import time

from django.core.cache import caches
from django.core.cache.backends.redis import RedisCache
from django.db import connection
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

logger = logging.getLogger("core.health")


def check_database():
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        cursor.fetchone()


def redis_client():
    """The raw Redis client behind Django's cache, or None if the cache isn't Redis."""
    # caches["default"] is the real backend object. (django.core.cache.cache is only a proxy
    # that forwards to it, so isinstance() on the proxy would always say "not Redis".)
    backend = caches["default"]
    if not isinstance(backend, RedisCache):
        return None
    # Django's RedisCache keeps its redis-py client in _cache. Asking it directly means
    # ResilientRedisCache's "pretend nothing happened" safety net can't hide an outage here.
    return backend._cache.get_client(None, write=True)


def check_redis():
    client = redis_client()
    if client is None:
        return False  # not configured
    client.ping()
    return True


def run_check(name, check):
    """Run one check and time it. Returns {"status": "ok"|"skipped"|"error", ...}."""
    start = time.perf_counter()
    try:
        ran = check()
    except Exception as error:  # any failure at all means "unhealthy", never a 500
        logger.warning("Health check %s failed: %s", name, error, extra={"check": name})
        return {"status": "error", "error": type(error).__name__}
    if ran is False:
        return {"status": "skipped"}
    return {"status": "ok", "ms": round((time.perf_counter() - start) * 1000, 1)}


class CheckSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["ok", "skipped", "error"])
    ms = serializers.FloatField(required=False, help_text="How long the check took.")
    error = serializers.CharField(required=False, help_text="The kind of error, if it failed.")


class HealthChecksSerializer(serializers.Serializer):
    database = CheckSerializer()
    redis = CheckSerializer()


class HealthSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["ok", "unhealthy"])
    checks = HealthChecksSerializer()


class HealthView(APIView):
    """No login (monitors can't log in), no throttle (they call often), and no session lookup:
    the check must not depend on anything but what it checks."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []

    @extend_schema(
        summary="Health check (PostgreSQL and Redis)",
        responses={200: HealthSerializer, 503: HealthSerializer},
    )
    def get(self, request):
        checks = {
            "database": run_check("database", check_database),
            "redis": run_check("redis", check_redis),
        }
        healthy = all(check["status"] != "error" for check in checks.values())
        response = Response(
            {"status": "ok" if healthy else "unhealthy", "checks": checks},
            status=200 if healthy else 503,
        )
        response["Cache-Control"] = "no-store"  # always a fresh answer, never a cached one
        return response

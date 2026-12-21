"""Tests for the Redis cache setup (D09.S2).

The rest of the test suite uses LocMemCache (see CACHES in settings), so these tests build cache
objects directly:
- against a port where nothing listens, to prove the site survives Redis being down;
- against the real local Redis, to show why a shared cache matters with several processes.
  These are skipped when Redis isn't running (e.g. on a machine without it).
"""

import logging
import socket

import pytest
from django.core.cache.backends.locmem import LocMemCache

from core.cache import ResilientRedisCache

LOCAL_REDIS = "redis://localhost:6379/15"  # database 15: kept apart from the dev cache in 0


def redis_cache(url, prefix="test"):
    """A ResilientRedisCache built the way settings.CACHES builds one."""
    return ResilientRedisCache(
        url,
        {
            "KEY_PREFIX": prefix,
            "OPTIONS": {"socket_connect_timeout": 0.5, "socket_timeout": 0.5},
        },
    )


def free_port():
    """A local port with nothing listening on it: connecting there fails at once."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def redis_is_running():
    try:
        with socket.create_connection(("localhost", 6379), timeout=0.2):
            return True
    except OSError:
        return False


needs_redis = pytest.mark.skipif(not redis_is_running(), reason="local Redis is not running")


# --- Redis down: the cache acts empty instead of raising -----------------------------------------


def test_when_redis_is_down_reads_return_nothing_and_writes_are_skipped(caplog):
    cache = redis_cache(f"redis://127.0.0.1:{free_port()}/0")

    with caplog.at_level(logging.WARNING, logger="core.cache"):
        assert cache.get("anything") is None
        assert cache.get("anything", default="fallback") == "fallback"
        assert cache.get_many(["a", "b"]) == {}
        assert cache.set("key", "value") is None
        assert cache.add("key", "value") is False
        assert cache.incr("counter") is None
        assert cache.delete("key") is False

    assert "Redis unavailable" in caplog.text


@pytest.mark.django_db
def test_when_redis_is_down_the_api_still_answers(api_client, settings):
    """A real request with a dead Redis as the cache: throttling and caching just skip."""
    dead = f"redis://127.0.0.1:{free_port()}/0"
    # Changing CACHES through the settings fixture makes Django rebuild its cache objects, and
    # the fixture puts the original back after the test.
    settings.CACHES = {
        "default": {
            "BACKEND": "core.cache.ResilientRedisCache",
            "LOCATION": dead,
            "OPTIONS": {"socket_connect_timeout": 0.2, "socket_timeout": 0.2},
        }
    }
    response = api_client.get("/api/cities/")

    assert response.status_code == 200


# --- Why a shared cache: two worker processes, one throttle counter ------------------------------


def test_locmem_gives_each_process_its_own_counter():
    """Two LocMemCaches with different names behave like the memory of two separate processes."""
    worker_1, worker_2 = LocMemCache("worker-1", {}), LocMemCache("worker-2", {})

    worker_1.set("throttle_anon_1.2.3.4", 1)

    assert worker_2.get("throttle_anon_1.2.3.4") is None  # worker 2 never saw the request


@needs_redis
def test_redis_shares_one_counter_between_processes():
    """Two cache objects = two processes. With Redis both see the same value."""
    worker_1, worker_2 = redis_cache(LOCAL_REDIS), redis_cache(LOCAL_REDIS)
    try:
        worker_1.set("throttle_anon_1.2.3.4", 1, timeout=30)

        assert worker_2.get("throttle_anon_1.2.3.4") == 1
        assert worker_2.incr("throttle_anon_1.2.3.4") == 2
        assert worker_1.get("throttle_anon_1.2.3.4") == 2
    finally:
        worker_1.delete("throttle_anon_1.2.3.4")


@needs_redis
def test_redis_keys_get_the_prefix_and_expire():
    cache = redis_cache(LOCAL_REDIS, prefix="mtm-test")
    try:
        cache.set("hello", "world", timeout=30)

        raw = cache._cache.get_client("hello")  # the plain redis-py client underneath
        # Django's key format is "<prefix>:<version>:<key>".
        assert raw.exists("mtm-test:1:hello") == 1
        assert 0 < raw.ttl("mtm-test:1:hello") <= 30  # seconds left before Redis deletes it
    finally:
        cache.delete("hello")

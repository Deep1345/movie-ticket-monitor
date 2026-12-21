"""A Redis cache that keeps the site working when Redis is down.

Django's own RedisCache raises an error if Redis can't be reached, so every request that touches
the cache (all of them: throttling reads it on every API call) would fail with a 500.

ResilientRedisCache catches those connection errors, logs a warning, and behaves like an empty
cache instead:
- reads return "nothing cached" (the default), so views fall back to the database;
- writes are skipped.

So with Redis stopped the API is slower (no cache) and rate limits aren't counted, but it keeps
answering. When Redis comes back, the next request uses it again: nothing to restart.
(Failure scenario 3 in IMPLEMENTATION_PLAN.md.)

Used from settings.CACHES when REDIS_URL is set.
"""

import functools
import logging

from django.core.cache.backends.redis import RedisCache
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError

logger = logging.getLogger(__name__)

# The errors that mean "Redis can't be reached right now". Other errors (a bug in our code,
# a wrong data type) are NOT caught: those should be seen and fixed.
UNAVAILABLE = (RedisConnectionError, RedisTimeoutError)


def _fall_back(result_when_down):
    """Decorator: if Redis is unreachable, log it and return a safe value instead of raising.

    result_when_down is a function of the call's arguments, so get() can return its `default`.
    """

    def decorate(method):
        @functools.wraps(method)
        def wrapper(self, *args, **kwargs):
            try:
                return method(self, *args, **kwargs)
            except UNAVAILABLE as error:
                logger.warning("Redis unavailable, cache %s skipped: %s", method.__name__, error)
                return result_when_down(*args, **kwargs)

        return wrapper

    return decorate


def _nothing(*args, **kwargs):
    return None


def _default(key, default=None, *args, **kwargs):
    return default


class ResilientRedisCache(RedisCache):
    """Django's RedisCache, except an unreachable Redis acts like an empty cache."""

    # Reads: "not in the cache".
    get = _fall_back(_default)(RedisCache.get)
    get_many = _fall_back(lambda *a, **k: {})(RedisCache.get_many)
    has_key = _fall_back(lambda *a, **k: False)(RedisCache.has_key)

    # Writes: skipped. add() returns False ("not added"), like when the key already exists.
    set = _fall_back(_nothing)(RedisCache.set)
    set_many = _fall_back(lambda *a, **k: [])(RedisCache.set_many)
    add = _fall_back(lambda *a, **k: False)(RedisCache.add)
    touch = _fall_back(lambda *a, **k: False)(RedisCache.touch)
    delete = _fall_back(lambda *a, **k: False)(RedisCache.delete)
    delete_many = _fall_back(_nothing)(RedisCache.delete_many)
    clear = _fall_back(lambda *a, **k: False)(RedisCache.clear)

    # Counters: there's no sensible number to return, so callers must handle None.
    incr = _fall_back(_nothing)(RedisCache.incr)
    decr = _fall_back(_nothing)(RedisCache.decr)

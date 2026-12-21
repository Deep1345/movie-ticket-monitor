"""Caching for the catalogue list endpoints: /api/cities/, movies/, theatres/ and showtimes/.

How it works
------------
The whole JSON body of a list response is stored in the cache (Redis), under a key built from
the request, e.g.

    catalog:1734771234567:localhost:8000/api/showtimes/?city=chennai&date=2026-12-24
            └ version ──┘ └ host ───────┘└ path + query (parameters sorted) ──────────┘

The next identical request is answered from the cache: no database queries at all.

Invalidation: the version number
--------------------------------
Cached pages must disappear as soon as the catalogue changes. Finding and deleting every key that
mentions, say, movie 37 would be slow and easy to get wrong. Instead, every key contains the
current *catalogue version*, and a change simply increases the version
(bump_catalog_version). From then on, all requests build keys with the new number, so they miss
and go to the database; the old entries are never read again, and Redis deletes them when their
time runs out (CATALOG_CACHE_SECONDS). One INCR invalidates everything at once.

When is the version bumped?
- Saving or deleting a City, Movie, Theatre or Showtime one at a time (admin, shell, Django code):
  signal handlers in catalog/signals.py.
- Bulk changes (bulk_create, queryset.update): these skip Django's signals, so the code doing
  them calls bump_catalog_version() itself (seed_data does; the Day 16+ ingestion must too).

If the cache is unreachable, catalogue_version() returns None and nothing is cached: every
request just goes to the database.
"""

import time

from django.conf import settings
from django.core.cache import cache
from rest_framework.response import Response

VERSION_KEY = "catalog:version"


def catalogue_version():
    """The current catalogue version, or None if the cache isn't available.

    The first value is the current time in milliseconds rather than 1. If Redis is ever emptied
    (restart, eviction), the version starts again from a new, larger number, so it can never
    land back on a number used before and serve pages cached under it.
    """
    version = cache.get(VERSION_KEY)
    if version is None:
        # add() only writes if the key is missing, so two requests starting at once agree.
        # timeout=None: the version itself never expires.
        cache.add(VERSION_KEY, int(time.time() * 1000), timeout=None)
        version = cache.get(VERSION_KEY)
    return version


def bump_catalog_version():
    """Invalidate every cached catalogue page by moving to a new version number."""
    try:
        cache.incr(VERSION_KEY)  # atomic in Redis: two bumps at once both count
    except ValueError:
        # incr() raises ValueError when the key doesn't exist yet: nothing is cached anyway,
        # and the next catalogue_version() call starts a fresh number.
        pass


def page_key(request):
    """The cache key for this request, or None if caching is unavailable."""
    version = catalogue_version()
    if version is None:
        return None
    # Sort the query parameters so ?city=pune&date=X and ?date=X&city=pune share one entry.
    query = request.query_params.copy()
    sorted_query = "&".join(
        f"{name}={value}" for name in sorted(query) for value in query.getlist(name)
    )
    # The host is part of the key because paginated responses contain absolute "next" links
    # (http://<host>/api/...), which must point at the host the client actually used.
    url = f"{request.path}?{sorted_query}" if sorted_query else request.path
    return f"catalog:{version}:{request.get_host()}{url}"


class CachedListMixin:
    """Add to a viewset to cache its `list` responses. Needs `ListModelMixin` (or a ModelViewSet).

    Responses carry an X-Cache header, HIT or MISS, so you can see the cache work:
        curl -si http://localhost:8000/api/cities/ | grep X-Cache
    Login, permissions and throttling still run on every request: DRF does those before list().
    """

    def list(self, request, *args, **kwargs):
        key = page_key(request)
        if key is not None:
            cached = cache.get(key)
            if cached is not None:
                # DRF renders this exactly like a fresh response (JSON, headers, status 200).
                return Response(cached, headers={"X-Cache": "HIT"})

        response = super().list(request, *args, **kwargs)
        # Only successful responses are stored; an error (e.g. 400 for a bad filter) is not.
        if key is not None and response.status_code == 200:
            cache.set(key, response.data, timeout=settings.CATALOG_CACHE_SECONDS)
        response["X-Cache"] = "MISS"
        return response

# Day 9: Watchlists UI and Redis caching

## 1. Summary

- **Watchlists in the browser.** `/watchlists` lists your watchlists with Pause/Resume and Delete, plus a form to
  create one. The API's field errors appear under the matching input. "Watch this movie" on any movie page opens
  the form already filled in.
- **Redis.** It's installed locally and is now Django's cache when `REDIS_URL` is set.
  - DRF's throttle counters moved there automatically. All gunicorn workers now share one count per client.
  - If Redis goes down, the site keeps working, just without a cache (`core/cache.py`).
- **Cached catalogue.** The four catalogue list endpoints are cached for 60 s. A repeated request is answered from
  Redis with **0 database queries**.
  - Any change to the catalogue invalidates every cached page at once, by bumping a *version number* that is part
    of every key.
- **Day 8 Own-it.** Each user can have at most 20 *active* watchlists.

## 2. Request walkthrough: `GET /api/showtimes/?date=2026-12-24&city=chennai`, twice

**First request (MISS)**

1. URL routing sends it to `ShowtimeViewSet.list`. DRF's `initial()` runs authentication, permission (`AllowAny`)
   and throttling. The throttle reads and writes `mtm:1:throttle_anon_<ip>` in Redis.
2. `CachedListMixin.list()` (`catalog/cache.py`) calls `page_key(request)`:
   - `catalogue_version()` reads `catalog:version` from Redis, e.g. `1797835439565`. If it's missing, it is set to
     the current time in milliseconds.
   - The query parameters are sorted, giving `city=chennai&date=2026-12-24`.
   - The key is `catalog:1797835439565:localhost:8000/api/showtimes/?city=chennai&date=2026-12-24`. Django adds
     its own prefix, so in Redis it's `mtm:1:catalog:…`.
3. `cache.get(key)` returns nothing, so we call the normal `super().list()`. That's the filter, pagination and
   serializer from Days 2–5: 2 SQL queries (COUNT and the page).
4. Status 200, so `cache.set(key, response.data, timeout=60)` stores the Python data, not the JSON text. The
   response gets `X-Cache: MISS`.

**Second request (HIT)**, a moment later, even with the parameters in another order:

1. The same throttle check runs, so cached responses are still rate-limited.
2. `page_key()` builds the same key, because the parameters are sorted. `cache.get(key)` finds the data.
3. `Response(cached, headers={"X-Cache": "HIT"})` is returned, and DRF renders it to JSON as usual.
   **No database queries**: the server log shows `0 queries`.

**Then someone edits a movie in the admin**

1. `movie.save()` sends Django's `post_save` signal. `catalogue_changed()` (`catalog/signals.py`) runs:
   - `bump_catalog_version()` does `INCR catalog:version` (1797835439565 → …566);
   - `transaction.on_commit(bump_catalog_version)` bumps once more after the commit (…567).
2. The next showtimes request builds a key with `…567`: a MISS, fresh data from PostgreSQL. The old `…565` entries
   are never read again, and Redis deletes them when their 60 s run out.

## 3. Key concepts

- **Cache backend.** Code talks to `django.core.cache.cache` (`get`, `set`, `incr`, `add`, `delete`). `CACHES`
  in settings decides what's behind it: `LocMemCache`, `RedisCache`, or our `ResilientRedisCache`.
- **Why local memory breaks with several processes.** gunicorn runs 2 workers on Render. With `LocMemCache`:
  - each worker counts throttles on its own, so a client gets twice the limit;
  - invalidating in one worker leaves the other serving stale pages;
  - a restart forgets everything.

  Redis is one server every process shares.
- **TTL (time to live).** Redis deletes a key itself when its time is up. `redis-cli ttl <key>` shows the seconds
  left: `-1` means "never expires" (our version key), and `-2` means "no such key".
- **Invalidation with a version key.** Don't hunt down stale keys; make them unreachable. Every key contains the
  current version, and a change increments it, so one `INCR` invalidates everything.
  - The cost is coarse invalidation: any change empties the whole catalogue cache, even pages that didn't depend
    on it.
- **Signals.**
  - `post_save` and `post_delete` let the catalogue announce changes without the views or admin knowing about the
    cache.
  - Bulk operations (`bulk_create`, `queryset.update()`) don't send them, so bulk code bumps by hand
    (`seed_data` does).
- **`transaction.on_commit`.** It runs code only after the data is really saved. Here it closes a race window:
  during the transaction, other requests still read the old rows and could cache them under the new version.
- **Fail open.**
  - When Redis is down, `ResilientRedisCache` behaves like an empty cache, so the API is slower but up.
  - Throttles stop counting until Redis is back: a deliberate choice of availability over strict limits.

**Caching trade-offs**

| | What it costs | How we handle it |
|---|---|---|
| **Staleness** | A cached page can be out of date | Data changes bump the version (immediate). Time-based changes (a show starting) are bounded by the 60 s TTL. |
| **Invalidation** | Easy to forget a write path | Signals for normal saves; explicit bumps for bulk writes; tests for each. Unknown writers (raw SQL) would be missed. |
| **Memory** | Every distinct URL is a separate entry | Short TTLs, so old versions expire by themselves. Redis can also be capped (`maxmemory` plus an eviction policy). |
| **Complexity** | One more service to run and monitor | Optional: without `REDIS_URL` the app uses local memory; if Redis dies, the app keeps working. |

## 4. Common mistakes

1. **Caching per process.** `LocMemCache` with several gunicorn workers works in development (one process) and
   misbehaves in production: limits double and pages stay stale. Shared state belongs in a shared store.
2. **Bumping only inside the transaction, or forgetting bulk writes.**
   - Inside the transaction alone, another request can re-cache old data under the new version before the commit.
   - `queryset.update()` and `bulk_create` skip signals, so the cache never hears about them (see
     `test_bulk_changes_need_an_explicit_bump`).
3. **Caching errors, or per-user data under a shared key.**
   - Only 200 responses are stored.
   - The catalogue is the same for everyone, so a shared key is right. Caching `/api/watchlists/` the same way
     would show one user's list to another.

## 5. Quiz

1. With 2 gunicorn workers and `LocMemCache`, a client sends 200 anonymous requests in a minute (limit 120/min),
   alternating between workers. Roughly how many get through, and why does Redis fix it?
2. An admin renames a movie. Which code runs, in what order, before the next `/api/movies/` request sees the new
   title?
3. `seed_data --reset` creates 2,633 showtimes with `bulk_create`. Why doesn't the signal handler notice, and what
   makes the cache refresh anyway?
4. Why does `catalogue_changed()` bump the version twice, once immediately and once in `on_commit`?
5. Redis is stopped. What happens to (a) `GET /api/cities/`, (b) the throttle limit, and (c) when Redis is started
   again?

## Answers

1. About 200, i.e. up to 120 per worker. Each worker keeps its own list of request times, so each sees only about
   100 requests and allows them all. With Redis, both workers read and write the same `throttle_anon_<ip>` key, so
   the 121st request in the minute gets 429 whichever worker handles it.
2. These steps run in order:
   1. The admin calls `movie.save()`, which sends `post_save`.
   2. `catalogue_changed()` runs `bump_catalog_version()` (an `INCR` in Redis) and registers a second bump with
      `on_commit`.
   3. The transaction commits, and the second bump runs.
   4. The next request builds its key with the new version, so it's a MISS and the title comes fresh from
      PostgreSQL.
3. `bulk_create` writes rows with one SQL statement and never calls `save()`, so no `post_save` signal is sent.
   `seed_data` registers `transaction.on_commit(bump_catalog_version)` itself, so the version moves on once the
   new data is committed. `test_seed_data_invalidates_the_cache` checks it.
4. The immediate bump makes the very next request (often in the same process, and in tests) miss.
   - But until the commit, other connections still read the *old* rows. One of them could cache that old data
     under the new version.
   - The bump after commit moves past those entries too. If the transaction rolls back, the `on_commit` bump never
     runs.
5. Here's what happens in each case:
   - (a) It still returns 200. `ResilientRedisCache.get` returns "not cached" and `catalogue_version()` returns
     None, so nothing is cached and the data comes from PostgreSQL. A warning is logged.
   - (b) Throttles can't count, so nobody is limited while Redis is down (fail open).
   - (c) The next request connects again automatically; nothing needs restarting. The version starts from a fresh
     timestamp if it was lost.

## 6. Own-it review

**Day 9 Own-it:** find the cache keys your requests created with `redis-cli`, and check their TTLs. Done during
the live check:

```console
$ redis-cli --scan --pattern 'mtm:*' | sort | while read k; do echo "$k ttl=$(redis-cli ttl "$k")"; done
mtm:1:catalog:1797835439565:localhost:8000/api/cities/   ttl=60
mtm:1:catalog:1797835439565:localhost:8000/api/showtimes/?city=chennai&date=2026-12-24   ttl=60
mtm:1:catalog:version   ttl=-1
mtm:1:throttle_anon_127.0.0.1   ttl=60
mtm:1:throttle_user_127.0.0.1   ttl=60
```

How to read them:
- **`mtm`** is our `KEY_PREFIX`, and **`1`** is Django's own key version (unused, always 1).
- **The `catalog:` keys** are cached pages, living 60 s (`CATALOG_CACHE_SECONDS`). `catalog:version` never expires
  (`-1`).
- **The throttle keys** live 60 s, as long as their window.
- **`throttle_user_…` for an anonymous visitor** is DRF's `UserRateThrottle`. It counts anonymous visitors by IP
  too, as well as `AnonRateThrottle`.

Try it yourself: `redis-cli monitor` prints every command live. Load a page in the browser and watch the `GET`s and
`SET`s; then save a movie in the admin and watch the `INCR`.

**Day 8 Own-it (the 20-active-watchlists cap):** done in `SubscriptionSerializer.check_active_limit()`, with
6 tests in `watchlists/tests/test_api.py`.
- **Where:** in the serializer, so it covers POST *and* a PATCH that resumes a paused watchlist. It checks only
  watchlists that *become* active, so editing or pausing never gets stuck at the limit.
- **Error:** `400 {"error": {"code": "validation_error", "message": "You already have 20 active watchlists, the
  maximum. Pause or delete one first.", "fields": {}}}`. It's not about one field, so it's the message, and the UI
  shows it at the top of the form.
- **Known gap:** two simultaneous requests at 19 could both pass and reach 21. Fixing that needs a lock, e.g.
  `select_for_update()` on the user row inside the transaction. That isn't worth it for a soft limit.

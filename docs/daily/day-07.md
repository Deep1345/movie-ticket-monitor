# Day 7 — Review and buffer (end of week 1)

## 1. Summary

**Today:**
- **D07.S1:** reviewed every open follow-up from days 1–6. Most were already resolved by later steps. Two were fixed:
  - **Swagger "Try it out" and CSRF.** drf-spectacular put the CSRF token into the page *at load time*, but login
    rotates the token, so the next POST (e.g. logout) failed with 403. A custom `requestInterceptor` now reads the
    current `csrftoken` cookie on every request.
  - `psycopg` + `psycopg-binary` were collapsed into the single line `psycopg[binary]`.
- **D07.S2:**
  - `README.md` covers setup, running, tests and handy commands.
  - `docs/architecture.md` traces one real request from a click to PostgreSQL and back, with the actual SQL.
  - Coverage is **98%** with branch coverage; every app module is at 100%. It found one untested path (Django's own
    `PermissionDenied`), which now has a test.
- **D07.S3:** these notes and the week-1 quiz.

**Week 1 in one paragraph.** There's a Django + DRF API over PostgreSQL:
- **Catalogue:** cities, movies, theatres and showtimes from a repeatable synthetic seed. Movies are filtered by city
  (only upcoming, non-cancelled shows count), and showtimes are filtered and paginated with stable ordering.
- **Accounts:** a custom user model with session login, CSRF checked everywhere, and 401 vs 403 done right.
- **Performance:** query counting and the N+1 problem fixed, annotated counts, and query plans read with and without
  indexes.
- **API quality:** one error format, rate limits, and factory-built tests.
- **UI and hosting:** a React UI with dark and light themes, and preparation for free hosting.

There are 176 tests at 98% coverage.

## 2. Request walkthrough

See [`docs/architecture.md`](../architecture.md), section 2, for the movie page's showtimes request, step by step,
from React to PostgreSQL and back.

## 3. Key concepts (week 1)

| Day | Concepts |
| --- | --- |
| 0 | Settings from environment variables (`django-environ`), pytest-django's test database (`CREATEDB`), ruff |
| 1 | Models, constraints (`UniqueConstraint`, CHECK via `PositiveIntegerField`), `on_delete`, indexes, admin, idempotent seed command |
| 2 | Serializers, viewsets and routers, django-filter, pagination with stable ordering, `select_related`, time zones (`__date` in IST), OpenAPI |
| 3 | Custom user model, sessions, authentication vs permission (401 vs 403), CSRF and token rotation |
| 4 | React + Vite proxy (same origin), cookies and CSRF from JavaScript |
| 5 | N+1, `annotate`/`aggregate`, `Q`/`F`, `distinct=True`, `EXPLAIN ANALYZE`, transactional DDL |
| 6 | Custom exception handler, throttling and where its state lives, factory_boy |
| 7 | Branch coverage; coverage ≠ correctness (mutation checks) |

## 4. Common mistakes (week 1 favourites)

1. `timezone.now()` in a class attribute: it freezes at server start.
2. Combining conditions on a multi-valued relation with `~Q`/`exclude` and getting "no row matches" instead of
   "no *matching* row".
3. Testing CSRF with a client that skips CSRF.
4. Paginating without a unique ordering, or an annotated queryset that loses `Meta.ordering`.
5. Judging an index on a tiny table.
6. Reusing a class-level QuerySet, so its result cache returns stale rows.

## 5. Quiz: week 1 (10 questions)

1. Why must `AUTH_USER_MODEL` be set before the first `migrate`, and what did changing it on Day 3 cost us?
2. `ProviderRecord` has a `UniqueConstraint` on `(source, external_id)`, not on `external_id` alone. Why?
3. `Theatre.city` uses `PROTECT`, but `Showtime.movie` uses `CASCADE`. What's the reasoning?
4. Why does the showtime list order by `("start_time", "id")` and not just `start_time`?
5. Why does `ShowtimeViewSet` filter `start_time >= now` in `get_queryset()` and not in the class-level `queryset`?
6. The "movies in a city" filter must ignore cancelled shows. Why is
   `filter(showtimes__theatre__city__slug=..., showtimes__status__in=SHOWING_STATUSES)` right, and
   `.exclude(showtimes__status="cancelled")` wrong?
7. A logged-out user calls `POST /api/auth/login/`. Who checks CSRF, and why can't we rely on DRF's
   `SessionAuthentication` for it?
8. Serializing 20 showtimes (with movie, theatre and city) from `Showtime.objects.all()` runs how many queries? Which
   single change makes it 1, and when would you use `prefetch_related` instead?
9. In a query plan, what is the difference between `Index Cond` and `Filter`? And why didn't the Day 1 index make the
   seeded movie query faster?
10. With 2 gunicorn workers and today's cache, how strict is the "5 logins per minute" limit really? What changes on
    Day 9?

## 6. Own-it review

Own-it tasks from week 1. **Update 2026-12-21:** all six were done by Claude at the developer's request (see
`PROGRESS.md`, "Week-1 Own-it tasks").

| Day | Task | Where |
| --- | --- | --- |
| 1 | Add `screen_name` to `Showtime` (migration, admin, seed) | `catalog/models.py`, migration `0003` |
| 2 | Add `?language=` to `/api/showtimes/` | `catalog/filters.py` |
| 3 | Accept `first_name` in register and return it from `me` | `accounts/serializers.py`, register form |
| 4 | In DevTools, match each UI action to its API request | `docs/ui-requests.md` |
| 5 | Query "sold-out shows per theatre for tomorrow" and check its plan | `query_plans.py`, `explain_query --sold-out` |
| 6 | `IsStaffOrReadOnly` permission class with tests | `core/permissions.py` |

**Decision needed from you:** Django created separate indexes on `Showtime.movie_id` and `Showtime.theatre_id`, but the
Day 1 composite indexes start with those same columns and cover them. Dropping the separate ones saves disk and write
time. Do you want that change? It's a one-line `db_index=False` per FK, plus a migration.

---

## Answers

1. Many tables (admin log, permissions, sessions; later watchlists) store foreign keys to the user table, and
   Django's own first migration creates `auth_user`. Switching later means rewriting those references across existing
   data, which is painful. On Day 3 we accepted resetting the dev database instead: all data, including your
   superuser, had to be recreated.
2. Different providers may use the same id for different things ("42" from source A is not "42" from source B). The
   pair is what identifies a row, and it's what the Day 18 ingestion will upsert on.
3. Deleting a city with theatres is almost certainly a mistake, and would silently wipe theatres, shows and later
   watchlists, so it's refused. A showtime has no meaning without its movie or theatre, so removing those should
   remove their shows.
4. Many shows share a start time. Without a unique tie-breaker, PostgreSQL may return tied rows in a different order
   on each query, so a row can appear on two pages or on none. `id` makes the order total and stable.
5. The class body runs once, when the server starts, so `timezone.now()` there would be frozen at that moment.
   `get_queryset()` runs per request, so "now" is always current.
6. Within one `filter()` call, conditions on a multi-valued relation must match **the same showtime**: "has a show
   here that is upcoming and not cancelled". `exclude(status="cancelled")` removes the movie if it has **any**
   cancelled show anywhere, even when it has other valid shows. That's a different question, and the wrong answer.
7. `LoginView` calls `check_csrf()` itself. DRF only checks CSRF inside `SessionAuthentication` once it has found a
   logged-in user, and a login request comes from a logged-out user. Without our check, "login CSRF" would be
   possible: another site logs the victim into the attacker's account.
8. 1 + 3×20 = **61**. Adding `select_related("movie", "theatre__city")` turns it into JOINs: **1** query (plus
   pagination's COUNT = 2). `prefetch_related` is for many-valued relations (a movie's showtimes, many-to-many),
   loaded with one extra `IN (...)` query per relation.
9. `Index Cond` is the part of the WHERE clause the index answers directly. `Filter` is checked after reading each
   row, and wastes reads ("Rows Removed by Filter"). At 1,680 rows, reading everything is so cheap that the index
   barely matters. At about 300,000 rows the index plan stayed at 0.09 ms, while the alternative took 12.5 ms.
10. Each worker keeps its own counters in its own memory (`LocMemCache`), so it's about **10** per minute across 2
    workers, and a restart resets them. On Day 9 Redis becomes the cache, all processes share one counter, and the
    limit is exactly 5.

---

Suggested commits, then the tag:

```
Prepare free hosting on Render + Neon
Day 6: consistent error format, throttling, factory_boy factories
Day 7: week-1 review — Swagger CSRF fix, README, architecture doc, coverage
```

```bash
git tag -a week-1 -m "Week 1: catalogue API, auth, performance, API quality, UI"
git push origin week-1
```

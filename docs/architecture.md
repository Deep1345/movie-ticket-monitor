# Architecture

How the Movie Ticket Monitoring system fits together today (end of week 1), and the path of one request from a click
in the browser to PostgreSQL and back. Later weeks add watchlists and alerts (week 2), and a synthetic provider,
Celery and live websocket alerts (week 3). This document grows with them.

## 1. The pieces

```
                 development                                     production (Render, see docs/deploy.md)
 ┌──────────────────────────────┐                       ┌──────────────────────────────────────────┐
 │ Browser (React app)          │                       │ Browser                                  │
 └──────────────┬───────────────┘                       └───────────────────┬──────────────────────┘
                │ http://localhost:5173                                     │ https://<service>.onrender.com
 ┌──────────────▼───────────────┐                       ┌───────────────────▼──────────────────────┐
 │ Vite dev server              │                       │ Render proxy (HTTPS ends here)           │
 │ - serves the React code      │                       └───────────────────┬──────────────────────┘
 │ - proxies /api → :8000       │                                           │ http + X-Forwarded-Proto
 └──────────────┬───────────────┘                       ┌───────────────────▼──────────────────────┐
                │                                       │ gunicorn → Django                        │
 ┌──────────────▼───────────────┐                       │ - WhiteNoise: /static/, /assets/         │
 │ Django runserver :8000       │                       │ - /api/, /admin/                         │
 │ - /api/  (DRF)               │                       │ - any other path → React index.html      │
 │ - /admin/                    │                       └───────────────────┬──────────────────────┘
 └──────────────┬───────────────┘                                           │ TLS
 ┌──────────────▼───────────────┐                       ┌───────────────────▼──────────────────────┐
 │ PostgreSQL 17 (Homebrew)     │                       │ Neon PostgreSQL                          │
 └──────────────────────────────┘                       └──────────────────────────────────────────┘
```

In both setups, the browser sees **one origin**: the UI and `/api/` share a host. That's why session cookies and CSRF
work without any CORS configuration.

| Part | Where | Job |
| --- | --- | --- |
| React UI | `frontend/src/` | Pages, routing (`react-router`), API calls (`api.js`), theme, maps (`TheatreMap.jsx`, Leaflet, loaded only on pages with a map). It holds no data of its own. Posters and map tiles load straight from TMDB and OpenStreetMap, not through our server. |
| Django project | `backend/config/` | Settings (all from environment variables), root URLs, error handlers. |
| `catalog` app | `backend/catalog/` | Cities, movies, theatres, showtimes: models, admin, filters, serializers, read-only API, `seed_data` and `explain_query` commands. |
| `accounts` app | `backend/accounts/` | Custom `User`, session auth returning 401, CSRF-checked register/login/logout/me. |
| `core` app | `backend/core/` | Cross-cutting pieces: the error format, the OpenAPI error docs, the dev query counter, serving the React app. |
| PostgreSQL | local / Neon | All data. Sessions are stored here too (`django_session`). |
| Cache | in-process memory | Throttle counters only. Becomes Redis on Day 9. |

## 2. One request, end to end

**The scenario:** on the movie page for *Kaveri Nights* (`/movies/2?city=bengaluru`), the user sees the list of
showtimes. That list comes from this request (development setup):

```
GET http://localhost:5173/api/showtimes/?movie=2&city=bengaluru
```

### In the browser

1. **Routing.** `react-router` matches `/movies/:id` (`frontend/src/main.jsx`) and renders `MovieShowtimes`
   (`frontend/src/pages/MovieShowtimes.jsx`).
2. **The data request.** The page calls
   `useApi(() => apiGetAll(`/api/showtimes/${query({ movie: id, city, date, format })}`))`.
   - `query()` (`frontend/src/api.js`) drops empty filters, so only `?movie=2&city=bengaluru` is sent.
   - `apiGetAll()` calls `apiGet()`, which does `fetch(url, {credentials: "same-origin"})`. The browser attaches the
     site's cookies: `csrftoken`, plus `sessionid` if logged in.
3. **The Vite proxy** (`frontend/vite.config.js`) forwards `/api/...` to `http://localhost:8000`, keeping the `Host`
   header (`changeOrigin: false`). Django therefore builds pagination links that point back at 5173.

### In Django

4. **gunicorn or runserver** turns the HTTP bytes into a `WSGIRequest` and calls Django's handler.
5. **Middleware, inward** (`MIDDLEWARE` in `backend/config/settings.py`, top to bottom):
   - `QueryCountMiddleware` (development only): starts counting SQL (`connection.execute_wrapper`).
   - `SecurityMiddleware`: in production, redirects plain HTTP to HTTPS and adds security headers.
   - `WhiteNoiseMiddleware`: not a static file, so it passes the request on.
   - `SessionMiddleware`: sets up a *lazy* `request.session` (no query yet).
   - `CommonMiddleware`, `CsrfViewMiddleware`: DRF views are CSRF-exempt here, because DRF decides itself.
   - `AuthenticationMiddleware`: sets up a lazy `request.user`.
6. **URL routing.** `config/urls.py` → `path("api/", include("catalog.urls"))`. The `SimpleRouter` matches
   `showtimes/` → `ShowtimeViewSet` with action `list`.
7. **DRF `APIView.initial()`:**
   - **Authentication:** `SessionAuthenticationWith401` reads `request._request.user`. With no session cookie that's
     `AnonymousUser`, and no query runs. With one, there's one `django_session` query and one `accounts_user` query.
   - **Permissions:** `AllowAny`, so the request passes.
   - **Throttles:** `AnonRateThrottle` checks the cache list `throttle_anon_<ip>` (under 120 per minute).
     `UserRateThrottle` doesn't apply to anonymous users.
8. **`ShowtimeViewSet.list()`** (`backend/catalog/views.py`):
   - `get_queryset()` takes
     `Showtime.objects.select_related("movie", "theatre__city").order_by("start_time", "id")` and adds
     `start_time >= now()`, which hides started shows.
   - `filter_queryset()`: `DjangoFilterBackend` runs `ShowtimeFilter` (`backend/catalog/filters.py`). `movie=2`
     becomes `movie_id = 2`, and `city=bengaluru` becomes `theatre__city__slug = 'bengaluru'`.
   - `paginate_queryset()`: `PageNumberPagination` (20 per page).

   Up to here, **no SQL has run**: QuerySets are lazy and only build the query.

### In PostgreSQL

9. **Query 1, the total for pagination:**
   ```sql
   SELECT COUNT(*) AS "__count"
   FROM catalog_showtime
   INNER JOIN catalog_theatre ON catalog_showtime.theatre_id = catalog_theatre.id
   INNER JOIN catalog_city    ON catalog_theatre.city_id   = catalog_city.id
   WHERE catalog_showtime.start_time >= '2026-12-20 05:45:12+00'
     AND catalog_city.slug = 'bengaluru'
     AND catalog_showtime.movie_id = 2;
   ```
10. **Query 2, the page itself:** the same JOINs plus `INNER JOIN catalog_movie`, selecting the columns of all four
    tables, with `ORDER BY start_time, id LIMIT 20`.
    - This is `select_related` at work: one query instead of 1 + 3×20 (Day 5).
    - PostgreSQL uses the `showtime_movie_start_idx (movie_id, start_time)` index. It reads the rows already sorted
      by time and stops early (`manage.py explain_query --movie 2 --city bengaluru` shows the plan).
    - Times are stored in **UTC** (`05:45+00` is 11:15 IST). Django converts them for display and for `__date`
      filters.

### Back out

11. **Serializer.** `ShowtimeSerializer` (`backend/catalog/serializers.py`) turns each `Showtime` into a dict, with
    nested `movie` and `theatre` summaries. Those come from the already-loaded JOIN columns, so no extra queries.
    `start_time` is rendered in Indian time (`2026-12-20T13:15:00+05:30`), and `price` as a string (`"300.00"`) so it
    stays exact.
12. **Pagination envelope:**
    `{"count": 28, "next": "http://localhost:5173/api/showtimes/?city=bengaluru&movie=2&page=2", "previous": null, "results": [...]}`.
13. **Renderer.** `JSONRenderer` (the only renderer) produces the bytes, with `Content-Type: application/json`.
14. **Middleware, outward** (bottom to top):
    - `SessionMiddleware` adds `Vary: Cookie`, because the answer could depend on who is logged in.
    - `SecurityMiddleware` adds `X-Content-Type-Options: nosniff`.
    - `QueryCountMiddleware` adds `X-Query-Count: 2` and logs
      `GET /api/showtimes/?movie=2&city=bengaluru 200 | 2 queries in 20.3 ms`.

### Back in the browser

15. `apiGet()` parses the JSON. `apiGetAll()` sees `next` and requests page 2 (28 shows = 2 pages, so 2 requests),
    then returns all 28 rows.
16. `useApi` stores them in state. React re-renders `MovieShowtimes`, groups the shows by day and venue (`groupBy`
    in `format.js`), and draws a `ShowtimeChip` per show, coloured by status.

**If something goes wrong** anywhere in steps 7–11 (bad filter value, throttled, crash),
`core.exceptions.api_exception_handler` returns `{"error": {"code", "message", "fields"}}` with the right status, and
the UI's `ApiError` carries those three parts to the page.

## 3. Where to look

| Question | File |
| --- | --- |
| What does a setting do / which environment variable sets it? | `backend/config/settings.py` |
| Which URL goes where? | `backend/config/urls.py`, `backend/*/urls.py` |
| What does the API return? | `/api/docs/` (Swagger UI), or `serializers.py` |
| Which filters exist? | `backend/catalog/filters.py` |
| How many queries does a page cost? | the `X-Query-Count` header, or the runserver log |
| What plan does PostgreSQL choose? | `python manage.py explain_query --help` |
| How is an error shaped? | `backend/core/exceptions.py` |

**Alerts:** how a change becomes a user's notification, and later a Telegram message, is in
[alerts-design.md](alerts-design.md). That covers the matching rules, the tables, and the "only your own
watchlists" rule.

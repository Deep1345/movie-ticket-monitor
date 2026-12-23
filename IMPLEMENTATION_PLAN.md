# Movie Ticket Monitoring — Implementation Plan for Claude Code

> **Read this whole file before doing anything.** It is your standing brief for this repository.
> You follow it step by step. You never work ahead of the step you were asked to do.

---

## 1. Your role and the purpose of this project

You are a senior backend engineer and a patient technical mentor, pairing with a **backend developer**
who is **learning** Django, Django REST Framework, PostgreSQL, Redis, FastAPI, Celery and Django Channels.

**The purpose of this project is learning backend engineering, not shipping fast.** The developer builds
the app with your help and then studies what you built, every single day. A working backend feature the
developer cannot explain is a failure. That means, for all backend work:

- Write clear, conventional, idiomatic code. Prefer the obvious, documented way over clever shortcuts.
- Write code in a human-friendly way, with simple comments in plain English that say what each part does and why.
  Use readable names, short functions, and a short docstring on every module, class and function. Explain anything
  that isn't obvious (a query, a constraint, a lock, a setting) as if to someone seeing the concept for the first time.
  The developer should be able to read any file top to bottom and understand what is going on.
- Keep changes small and focused, so one step can be read and understood in one sitting.
- Explain *why*, not just *what*: in your progress entries, name the concepts and the alternatives you rejected.
- When there are two reasonable approaches, pick the standard one and mention the other briefly.
- Never hide complexity behind a library or abstraction the plan did not ask for.

**The frontend is not a learning area.** You build the UI freely, quickly and without explanations
(see "UI steps" in section 2). It exists only so the backend can be demonstrated in a browser.

The product: a web app for Indian cinemas that tracks movies, theatres, showtimes and seat availability,
lets users save watchlists, detects changes (new shows, seats available again, sold out, cancelled) and
alerts users live in the browser. Real ticketing APIs are **not** used; a synthetic FastAPI provider
simulates them. Ticket purchasing and payments are out of scope.

---

## 2. How you work: one step at a time

Every day below is broken into numbered steps, for example `D08.S2`.

1. **Only do the step you are asked to do.** The developer will say, for example, "Do D08.S2" or
   "next step". "Next step" means the first step not yet marked done in `PROGRESS.md`.
2. **Before you write code for a backend step**, state your plan in 3–8 bullets: files you will create or
   change, and why. If anything is ambiguous or conflicts with the existing code, ask before building.
3. **Implement the step**, and only that step. If you notice something outside the step that should
   change, write it under "Suggestions" in the progress entry instead of doing it.
4. **Verify the step**: run migrations, the relevant tests, and linters for anything you touched.
   A step is not done while anything fails.
5. **Record the step** in `PROGRESS.md` (format in section 4).
6. **Stop.** End your reply with a short summary and: *"D08.S2 is done. Review it, then say 'next step'."*
   Do not start the next step on your own.

At the **last step of each day**, also write the daily learning note (section 4.2).

### UI steps

Steps marked **[UI]** build the frontend. For these:

- Use any simple frontend approach you judge fastest and most maintainable (see section 3.3). No plan needed.
- No explanations, no "Concepts to study", no teaching. A short `PROGRESS.md` entry is enough:
  what was built, files, and how to run it.
- The UI calls only the documented `/api/` and `/ws/` endpoints and contains no business rules
  (no matching logic, no permission logic, no status calculations).
- If the UI needs data or behaviour the API does not provide, **stop and propose the API change**.
  That change is backend work: it gets its own step, plan and explanation.
- Leave UI topics out of the daily learning note, except one line on how to run the UI.

### Ground rules

- Do not edit `IMPLEMENTATION_PLAN.md`. If the plan looks wrong, say so and propose a change.
- Ask before adding any backend dependency not named in the plan.
- Never delete or rewrite the developer's own code without asking. They write some backend code by hand
  ("Own it" tasks) and you review it when asked.
- Never commit secrets. Settings come from environment variables; keep `.env.example` up to date.
- Do not create git commits unless asked. Suggest a commit message at the end of each day.
- If a step turns out to be too big, split it, tell the developer, and do only the first part.

---

## 3. Architecture and conventions

### 3.1 Architecture

- **API-first.** `backend/` is Django + DRF serving JSON under `/api/` and WebSocket under `/ws/`.
  It renders no HTML pages except the Django admin. `frontend/` is a thin UI that gets every piece of data
  from the API.
- **Business logic lives in services**: `backend/alerts/services.py` and `backend/ingestion/services.py`.
  Views, serializers, consumers, Celery tasks and management commands only call services.
- **Idempotency everywhere.** Retries, duplicate tasks and reconnects deliver at least once, so the same
  input must never create a second event or notification. Enforce it with database unique constraints,
  not only Python checks.
- **Provider-ready models.** Catalogue models carry `source`, `external_id`, `updated_at`, with a unique
  constraint on (`source`, `external_id`).
- **Auth:** Django session auth with CSRF. In development the UI's dev server proxies `/api` and `/ws`
  to Django, so both share one origin and the session cookie works for WebSocket too.

### 3.2 Repository layout

```text
movie-ticket-monitoring/
  backend/        Django + DRF (API only)
    config/       settings, urls, asgi, celery
    catalog/      cities, movies, theatres, showtimes
    accounts/     auth API
    watchlists/   subscriptions
    alerts/       change events, notifications, services.py
    ingestion/    provider adapters, sync runs, services.py
    core/         health check, logging, shared utilities
  frontend/       thin UI (built freely by Claude Code)
  provider/       FastAPI synthetic provider
  contracts/      shared Pydantic schemas (provider <-> ingestion)
  docs/daily/     daily learning notes (you write these)
  docker-compose.yml
  PROGRESS.md     step-by-step log (you write this)
  IMPLEMENTATION_PLAN.md   this file
```

If the existing project already uses different names (for example an app called `cinema`), keep what
exists unless the developer agrees to rename, and note the mapping in `PROGRESS.md`.

### 3.3 Stack

| Area | Choice |
| --- | --- |
| Database | PostgreSQL only (no SQLite) |
| Cache | Redis via Django's cache framework (from Day 9) |
| API | Django REST Framework, `django-filter`, `drf-spectacular` (schema at `/api/schema/`, Swagger UI at `/api/docs/`) |
| Backend tests | `pytest`, `pytest-django`, `factory_boy`, `respx` for mocking `httpx`, `coverage` |
| Frontend | Your choice. Keep it simple and dependency-light; it must run with one command and use a dev proxy for `/api` and `/ws` |
| Provider | FastAPI, Pydantic, Uvicorn |
| Background | Celery, Celery Beat, Redis, Flower |
| Live updates | Django Channels, Daphne, Redis channel layer |
| Runtime | Docker Compose |

### 3.4 API contract

| Method | Path | Purpose | Auth | Day |
| --- | --- | --- | --- | --- |
| GET | `/api/schema/`, `/api/docs/` | OpenAPI schema and Swagger UI | Public | 2 |
| GET | `/api/cities/` | List cities, with counts of movies and theatres | Public | 2, 5 |
| GET | `/api/movies/?city=&search=&language=` | Movies, optionally those showing in a city | Public | 2 |
| GET | `/api/movies/{id}/` | Movie detail | Public | 2 |
| GET | `/api/theatres/?city=`, `/api/theatres/{id}/` | Theatres | Public | 2 |
| GET | `/api/showtimes/?city=&movie=&theatre=&date=&format=&language=` | Showtimes with status and seats left | Public | 2 |
| GET | `/api/auth/csrf/` | Sets the CSRF cookie | Public | 3 |
| POST | `/api/auth/register/`, `/api/auth/login/`, `/api/auth/logout/` | Account and session | Public / user | 3 |
| GET | `/api/auth/me/` | Current user, or 401 | User | 3 |
| GET, POST | `/api/watchlists/` | The user's own watchlists | User | 8 |
| PATCH, DELETE | `/api/watchlists/{id}/` | Edit, pause or delete one | Owner | 8 |
| GET | `/api/notifications/?unread=&after_id=&type=` | The user's alerts, newest first | User | 10 |
| GET | `/api/notifications/unread-count/` | Badge count | User | 10 |
| POST | `/api/notifications/{id}/read/`, `/api/notifications/read-all/` | Mark as read | Owner | 10 |
| GET | `/api/health/` | Database and Redis health | Public | 13 |
| GET | `/api/sync-runs/?city=` | Ingestion health | Staff | 18 |
| WS | `/ws/notifications/` | Live alerts for the logged-in user | User | 20 |

Lists are paginated (page size 20). Errors use one consistent JSON shape (defined on Day 6).
Another user's object returns 404.

---

## 4. Reporting what you did

### 4.1 `PROGRESS.md` — after every step

Create `PROGRESS.md` at the repo root on your first step if it doesn't exist. Append one entry per
completed step, newest at the bottom.

**Backend steps** use exactly this format:

```markdown
## D08.S2 — Watchlist serializer validation  ✅ Done
**Date:** YYYY-MM-DD

**What was done**
- One bullet per meaningful change.

**Files**
- `backend/watchlists/serializers.py` — created: validation for date range and theatre/city
- `backend/watchlists/tests/test_api.py` — changed: added validation tests

**How to verify**
- Exact commands or requests the developer can repeat, with the expected result.

**Concepts to study**
- 2–4 concepts this step used, one line each on why they matter here.

**Decisions and trade-offs**
- What you chose, what you didn't, and why.

**Suggestions / follow-ups** (not done)
- Anything you noticed outside the step's scope.
```

**[UI] steps** use a short entry:

```markdown
## D04.S1 — [UI] Catalogue pages  ✅ Done
**Built:** one or two lines.  **Files:** main files.  **Run:** command and URL.
```

If a step is blocked or partly done, mark it `⚠️ Partial` or `⛔ Blocked` and say exactly what is missing.

At the top of `PROGRESS.md` keep a short status block, updated every step:

```markdown
# Progress
**Current day:** 8   **Last completed step:** D08.S2   **Next step:** D08.S3
```

### 4.2 `docs/daily/day-NN.md` — at the end of each day

Write this after the day's last step. It is the developer's study guide for the day's **backend** work:

1. **Summary** — what exists now that didn't exist this morning (3–5 sentences).
2. **Request walkthrough** — trace one real request through today's code in order
   (URL → view → serializer → service → model → database → response), naming files and functions.
3. **Key concepts** — each with a short explanation tied to this codebase.
4. **Common mistakes** — 2–3 things beginners usually get wrong with today's topics.
5. **Quiz** — 5 questions, answers at the bottom under an "Answers" heading.
6. **Own-it review** — if the developer did the day's "Own it" task and asked for a review, your feedback.

On a day with only UI work, the note is one line on how to run the UI.

---

## 5. Day-by-day steps

Each day lists its goal, its steps, and the "Own it" task the developer does by hand (you only review it,
when asked). Do not implement "Own it" tasks.

### Day 0 — Inspect the existing setup

Project setup is already done by the developer.

- **D00.S1** Inspect the repository: Python and Django versions, installed packages, settings, apps, database
  config, git status. Confirm PostgreSQL is configured and `migrate` runs. Create `PROGRESS.md`, record what
  exists and any gaps against section 3 (names, layout, missing tools). Fix nothing yet; list proposed fixes.
- **D00.S2** After the developer approves, apply the agreed fixes (for example move the project under `backend/`,
  add `pytest`/`pytest-django`, add `.env.example`). Write `docs/daily/day-00.md`.

---

### Week 1 — Catalogue API, auth API and API quality

#### Day 1 — Catalogue models, admin and seed data

Goal: catalogue data exists in PostgreSQL and is browsable in the admin. No API yet.

- **D01.S1** Create the `catalog` app with models `City`, `Movie` (title, language, certificate, runtime,
  release_date), `Theatre` (city FK, name, area), `Showtime` (movie FK, theatre FK, start_time, format, language,
  price, status, seats_left). Status choices: `available`, `filling_fast`, `sold_out`, `cancelled`. Every model has
  `source`, `external_id`, `updated_at` and a unique constraint on (`source`, `external_id`). Add indexes on
  Showtime (`theatre`, `start_time`) and (`movie`, `start_time`). Make and run migrations.
- **D01.S2** Register all models in the admin with useful `list_display`, `list_filter`, `search_fields`.
- **D01.S3** Management command `seed_data --reset --seed 42`: 5 cities, 12 movies, ~30 theatres, showtimes for
  the next 7 days, `source="seed"`. Same seed gives the same data.
- **D01.S4** Model tests (constraints, `__str__`, seed is deterministic). Write `docs/daily/day-01.md`.

Own it: add a `screen_name` field to `Showtime` (model, migration, admin).

#### Day 2 — Catalogue API with DRF and OpenAPI

Goal: the public catalogue endpoints from the API contract, documented in Swagger UI.

- **D02.S1** Install and configure DRF, `django-filter`, `drf-spectacular`; global pagination (20); schema at
  `/api/schema/` and Swagger UI at `/api/docs/`.
- **D02.S2** Serializers and read-only viewsets for cities, movies and theatres, with the contract's filters.
- **D02.S3** Showtimes endpoint with a short nested movie/theatre summary and the contract's filters except
  `language` (the developer adds that). Use `select_related`/`prefetch_related` so list endpoints run a fixed
  number of queries.
- **D02.S4** API tests, including `django_assert_num_queries` for every list endpoint. Write `docs/daily/day-02.md`.

Own it: add the `?language=` filter to showtimes, with a test.

#### Day 3 — Auth API, sessions and CSRF

Goal: users can register, log in and out through the API, safely.

- **D03.S1** Create the `accounts` app. DRF defaults: `SessionAuthentication`, default permission
  `IsAuthenticated`; mark catalogue views `AllowAny` explicitly.
- **D03.S2** Endpoints: `csrf` (`ensure_csrf_cookie`), `register` (Django password validators), `login`,
  `logout`, `me` (401 when logged out).
- **D03.S3** Tests: login creates a session; `me` returns 401 when logged out; POST without a CSRF token is
  rejected (`enforce_csrf_checks=True`). Write `docs/daily/day-03.md`, including a `curl` cookie-jar walkthrough.

Own it: add `first_name` to register and to the `me` response.

#### Day 4 — [UI] Catalogue and login UI

Goal: the backend from days 1–3 can be used in a browser. Pure UI day; nothing to study.

- **D04.S1** [UI] Create `frontend/` with a dev proxy for `/api` and `/ws`. Pages: city picker, movies in a city,
  movie showtimes (grouped by date and theatre, status badges, filters in the URL), theatre page. Show a
  "Synthetic data" label.
- **D04.S2** [UI] Login, register and logout; the current user in the header; protected pages redirect to login.
  Write a one-line `docs/daily/day-04.md` on how to run the UI.

Own it: use the browser's developer tools to watch the requests the UI makes, and match each one to its
endpoint in Swagger UI. Note any request you can't explain.

#### Day 5 — PostgreSQL and ORM performance

Goal: understand what queries Django sends and make them fast.

- **D05.S1** Add query logging in development (log SQL and query counts per request). Show the N+1 problem on
  purpose in a test, then fix it, and explain the difference in the progress entry.
- **D05.S2** Add movie and theatre counts to `/api/cities/` using `annotate(Count(..., distinct=True))`; explain
  `annotate` vs `aggregate`, and `Q`/`F` expressions with one example each in the code or tests.
- **D05.S3** A management command `explain_query` that prints `EXPLAIN ANALYZE` for the main showtime list query.
  Show the plan with and without the Day 1 index. Write `docs/daily/day-05.md`, including how to read a query plan.

Own it: write a query for "sold-out shows per theatre for tomorrow" and check its plan with `explain_query`.

#### Day 6 — API quality: errors, permissions, throttling and factories

Goal: an API that behaves consistently and safely when used wrongly.

- **D06.S1** One consistent error format via a custom DRF exception handler (validation, 401, 403, 404, 429, 500),
  documented in the schema. Tests for each.
- **D06.S2** Throttling: anonymous and user rates, and a stricter rate on login. Explain where throttle state is
  stored and why that changes on Day 9.
- **D06.S3** Introduce `factory_boy` factories for all catalogue and user models; refactor existing tests to use
  them. Write `docs/daily/day-06.md`.

Own it: add a custom permission class `IsStaffOrReadOnly` with tests (not used yet; it's for Day 18).

#### Day 7 — Review and buffer

- **D07.S1** Finish anything left from days 1–6 (check `PROGRESS.md` for partial steps).
- **D07.S2** Write `README.md` (run backend and UI) and `docs/architecture.md` tracing one API request from the
  browser to PostgreSQL and back. Run all tests with a coverage report.
- **D07.S3** Write `docs/daily/day-07.md`: a 10-question quiz covering week 1, with answers. Suggest the commit
  message and tag `week-1`.

---

### Week 2 — Watchlists, alert logic and notifications

#### Day 8 — Watchlists API

Goal: users manage their own watchlists through the API, and can never touch anyone else's.

- **D08.S1** Create the `watchlists` app with `Subscription`: user, city (required), movie, theatre, format,
  date_from, date_to (optional; empty = any), `event_types` (PostgreSQL `ArrayField`), `is_active`, `created_at`.
- **D08.S2** Serializer with validation: `date_to >= date_from`; theatre must be in the chosen city.
- **D08.S3** `/api/watchlists/` viewset: `get_queryset` filtered to `request.user`, `perform_create` sets the user.
- **D08.S4** Tests: another user's watchlist returns 404; invalid data returns field errors. Write `docs/daily/day-08.md`.

Own it: cap each user at 20 active watchlists with a clear validation error.

#### Day 9 — Watchlists UI and Redis caching

Goal: watchlists usable in the browser, and a first look at Redis through caching.

- **D09.S1** [UI] My Watchlists page (list, pause, delete) and a create form showing the API's field errors;
  a "Watch this movie" button on the movie page.
- **D09.S2** Install Redis locally; configure Django's cache framework with Redis; move throttle state to it.
  Explain why the default local-memory cache breaks with several processes.
- **D09.S3** Cache the catalogue list endpoints. Invalidate on change with a version key bumped when catalogue
  data is saved. Tests prove a cache hit, and that a change is visible immediately. Write `docs/daily/day-09.md`,
  including the trade-offs of caching (staleness, invalidation, memory).

Own it: use `redis-cli` to find the cache keys your requests created, and check their TTLs.

#### Day 10 — Events and notifications API

Goal: the data model and API for alerts exist.

- **D10.S1** Create the `alerts` app with `ChangeEvent` (type: `new_movie_in_city`, `new_showtime`,
  `seats_available`, `filling_fast`, `sold_out`, `cancelled`; showtime/movie/theatre/city FKs; `old_status`,
  `new_status`; unique `event_key`; `created_at`) and `Notification` (user, subscription, event, `is_read`,
  `created_at`; unique on subscription + event). Register both in admin.
- **D10.S2** Notification endpoints from the contract: list with `unread`/`after_id` filters, `unread-count`,
  `read`, `read-all` (as `@action`s).
- **D10.S3** Tests, including that users only see their own notifications. Write `docs/daily/day-10.md`.

Own it: add the `?type=` filter on notifications.

#### Day 11 — Core logic in services.py

Goal: the heart of the project — turning a change into the right alerts, exactly once.

- **D11.S1** `detect_changes(old, new)` in `alerts/services.py`, returning event objects with
  `event_key = hash(type, showtime, new_status)`. Pure function, unit-tested.
- **D11.S2** `match_subscriptions(event)` as one query: empty field = any; only active subscriptions created
  before the event.
- **D11.S3** `record_change(showtime_data)`: inside `transaction.atomic()`, `select_for_update()` on the showtime,
  update state, save events, create notifications with `bulk_create(ignore_conflicts=True)`. Add a 10-minute
  cooldown so available → sold out → available alerts once.
- **D11.S4** Management command `simulate_change --type new_showtime|restock|sell_out|cancel --city <slug>` that
  only calls these services. Write `docs/daily/day-11.md`.

Own it: write the "filling fast" rule (for example, under 20% of seats left).

#### Day 11b — Telegram alerts (added 2026-12-21, developer's request; demo only)

Goal: alerts also arrive as Telegram messages. Telegram only: free, no new dependency, our own wording.
Email and WhatsApp (Twilio) were compared and dropped for now; see `PROGRESS.md`.
Full design: `docs/alerts-design.md`.

**Rule:** Telegram only delivers notifications that already exist, and a notification only exists when a change
matched one of the user's own active watchlists (Day 11 matching). No separate feed and no extra matching. In-app
and Telegram always show the same alerts.

- **D11b.S1** Database:
  - `Subscription.telegram` (default `True`): per-watchlist "also send to Telegram";
  - `TelegramLink` (one per user: chat id, one-time connect code, active);
  - `Delivery` (notification, channel, status, attempts, sent time, last error; unique on notification +
    channel), so a failed send can be retried and nothing is sent twice.

  The bot token lives only in environment settings, never in git.
- **D11b.S2** "Connect Telegram": a one-time deep link `t.me/<bot>?start=<code>`, and a webhook endpoint
  protected by Telegram's secret-token header that saves the chat id. Disconnect, and switching off automatically
  when the user blocks the bot (403).
- **D11b.S3** Sending, after commit, with plain HTTPS calls to the Bot API:
  - a Delivery is created only when the user is linked and the watchlist has `telegram` on;
  - grouped, at most one message per user every few minutes;
  - each line names the watchlist that matched;
  - retry-safe.

  UI: connect and disconnect on the Account page, and a Telegram toggle per watchlist. Tests with the Telegram API
  mocked, including "no watchlist match → no Telegram message". Write `docs/daily/day-11b.md`, including how to
  create the bot with @BotFather.

#### Day 12 — Testing the logic

Goal: the services are proven correct, including under concurrency.

- **D12.S1** List the edge cases for `alerts/services.py` and **wait for the developer to choose** which to test.
- **D12.S2** Tests for: each change type, duplicate input, city/theatre/format matching, subscriptions created
  after the event, and the cooldown.
- **D12.S3** Concurrency test: two threads updating the same showtime (`transaction=True`) produce one event.
  Services coverage above 90%. Write `docs/daily/day-12.md`, explaining isolation levels and row locks in PostgreSQL.

Own it: write one test completely by hand.

#### Day 13 — Alerts UI and observability basics

Goal: alerts visible in the browser, and a backend you can see inside.

- **D13.S1** [UI] Alerts page (newest first, unread styling, mark one/all read) and an unread badge polling
  `/api/notifications/unread-count/` every 15 seconds (replaced by WebSocket on Day 20).
- **D13.S2** Structured JSON logging with a request-ID middleware; the ID is returned in a response header and
  included in every log line for that request. Log each `record_change` with its event keys.
- **D13.S3** `/api/health/` checking PostgreSQL and Redis, returning 200 or 503. Tests. Write `docs/daily/day-13.md`.

Own it: follow one `simulate_change` through the logs by its request or event ID.

#### Day 14b — Theatre managers (added 2026-12-23, developer's request)

Goal: a second role. Theatre managers change their own theatres' shows, and every change goes through
`record_change()`, so it alerts matching watchlists in the app and on Telegram. This makes alerts easy to test by hand.

- **D14b.S1** A `theatre_managers` app with `TheatreManager(user, theatre)`, unique per pair. Being a manager means
  having at least one row; only an admin creates them. Admin page, `is_theatre_manager` in `/api/auth/me/`, and a
  `create_demo_managers` command (password from `DEMO_MANAGER_PASSWORD`, never committed).
- **D14b.S2** `/api/manage/`: theatres, movies, showtimes (list, add, edit price/seats/screen, a status action). No
  delete: a show that shouldn't happen is cancelled, which tells the people watching it.
  - Rules: only your own theatres (others are 404); shows that started and cancelled shows are locked (409);
    no clashing shows on one screen.
  - Status changes are made under a row lock. Writes have their own `manage` rate limit.
- **D14b.S3** [UI] A `/manage` page and a "Manage" header link for managers only. Each change shows how many alerts it
  sent.
- **D14b.S4** Tests (permissions, every alert type, rules, demo command). A browser check: the manager acts, the
  watching user's badge and alerts update. Create the demo managers locally and on Neon. Write `docs/daily/day-14b.md`.

Own it: let a manager change a show's start time. Decide which alert that should send, and why.

#### Day 14 — Review and buffer

- **D14.S1** Finish anything left from days 8–13.
- **D14.S2** An API-level end-to-end test with `APIClient`: register, log in, create a watchlist, call the
  services as `simulate_change` does, read the notification.
- **D14.S3** Update `docs/architecture.md` with the alert flow. Write `docs/daily/day-14.md` with a week-2 quiz.
  Suggest the commit message and tag `week-2`.

---

### Week 3 — Synthetic provider, Celery, live alerts and Docker

#### Day 15 — Docker Compose

Goal: the whole stack starts with `docker compose up`.

- **D15.S1** Dockerfile for the backend; settings from environment variables via `django-environ`; update
  `.env.example`. [UI] Containerise the frontend dev server.
- **D15.S2** `docker-compose.yml` with `postgres`, `redis`, `backend`, `frontend`; healthchecks; backend waits for
  its dependencies and runs migrations on start; the UI proxy target comes from an environment variable.
- **D15.S3** Confirm tests run with `docker compose exec backend pytest`. Write `docs/daily/day-15.md`.

Own it: change the exposed backend port and fix everything that breaks.

#### Day 16 — FastAPI provider: basics and contracts

Goal: a separate service that behaves like a real ticketing API.

- **D16.S1** `contracts/` with Pydantic models `City`, `Movie`, `Theatre`, `Showtime`, `Availability`; every
  record has `source="synthetic"`, `external_id`, `fetched_at`.
- **D16.S2** `provider/` FastAPI app with a seeded in-memory world. `external_id` is a hash of theatre, movie and
  start time, never a counter (failure scenario 7).
- **D16.S3** Endpoints: `GET /cities`, `/movies?city=`, `/theatres?city=`, `/showtimes?city=&date=`,
  `/availability?ids=`; list responses include `complete: bool` and `count`. Add the service to compose.
- **D16.S4** Tests with `TestClient`, including "restart gives the same IDs". Write `docs/daily/day-16.md`.

Own it: add a `GET /health` endpoint.

#### Day 17 — Provider simulates time and failures

Goal: the provider produces realistic, repeatable changes and failures on demand.

- **D17.S1** Virtual clock: `POST /admin/clock/advance?minutes=N`; drift as it moves (seats sell down, statuses
  change, new shows appear, a few are cancelled), with seeded randomness.
- **D17.S2** Scenario endpoints `POST /admin/scenarios/{name}`: `release_movie`, `add_showtime`, `restock_seats`,
  `cancel_show`.
- **D17.S3** Failure switches: error rate, extra latency, stale `fetched_at`, incomplete snapshot
  (`complete=false`, missing rows; failure scenario 2). Tests. Write `docs/daily/day-17.md`.

Own it: add a `sell_out_show` scenario.

#### Day 18 — Ingestion in Django

Goal: Django pulls provider data and turns changes into alerts.

- **D18.S1** `ingestion` app: `ProviderAdapter` interface and `SyntheticProviderAdapter` using `httpx`, validating
  responses with the `contracts` models. Tests with `respx`.
- **D18.S2** `SyncRun` model (city, started, finished, status, error, counts) and `ingestion/services.py`
  `sync_city(city)`: fetch → upsert on (`source`, `external_id`) → hand changes to `alerts.services`.
- **D18.S3** Safety rules: the first sync of a city is a silent baseline (scenario 5); no removal detection when
  `complete=false` (scenario 2); provider restarts create no events (scenario 7). Tests for each.
- **D18.S4** `sync_provider --city` command and staff-only `/api/sync-runs/` (using the Day 6 permission class).
  [UI] A staff "Sync status" page. Write `docs/daily/day-18.md`.

Own it: add an `items_changed` count to `SyncRun` and expose it in the API.

#### Day 19 — Celery and Redis

Goal: ingestion runs on its own, reliably.

- **D19.S1** Celery app (`config/celery.py`) with Redis as broker; `sync_city` becomes a task with `acks_late`
  and exponential-backoff retries on provider errors.
- **D19.S2** Per-city lock so two runs for one city never overlap; Celery Beat schedules each active city every
  2 minutes on one shared queue. Add `worker`, `beat` and `flower` to compose.
- **D19.S3** Tests for failure scenarios 1 (two workers, one showtime), 3 (Redis stopped mid-run: tasks resume,
  nothing lost) and 4 (same task twice: nothing new). Write `docs/daily/day-19.md`.

Own it: change the schedule to 1 minute for one city only.

#### Day 20 — Live alerts with Channels

Goal: alerts appear in the browser within seconds, and none are lost on reconnect.

- **D20.S1** Add `channels`, `daphne` and a Redis channel layer. `NotificationConsumer` at `/ws/notifications/`
  with `AuthMiddlewareStack`, joining group `user_<id>`. Test with `WebsocketCommunicator`, including that
  anonymous connections are rejected.
- **D20.S2** Push new notifications from `transaction.on_commit` with `group_send`; catch and log Redis errors,
  since the alert is already stored (scenario 3). Test that `?after_id=` returns exactly the missed alerts.
- **D20.S3** [UI] WebSocket client: reconnect with backoff; on every (re)connect fetch
  `/api/notifications/?after_id=<last seen>`; ignore ids already shown (scenario 6); toast and badge update.
  Remove the Day 13 polling. Write `docs/daily/day-20.md` (backend side only).

Own it: write a small Python script that connects to `/ws/notifications/` with a logged-in session and prints alerts.

#### Day 21 — End-to-end tests and demo

- **D21.S1** Acceptance test: user watches Movie X in Bengaluru → `add_showtime` scenario → sync → exactly one
  notification.
- **D21.S2** Automate all seven failure scenarios (section 6) as tests where possible; list any manual ones in the README.
- **D21.S3** Final `README.md` and `docs/architecture.md`; a demo script the developer can follow. Write
  `docs/daily/day-21.md` with a whole-project quiz. Suggest the commit message and tag `v0.1`.

---

## 6. Failure scenarios (must be handled and tested)

| # | Scenario | Expected behaviour | How to handle it | Days |
| --- | --- | --- | --- | --- |
| 1 | Two workers update the same showtime at once | One state change, one event, one set of alerts | `select_for_update()` inside the transaction; unique `event_key` as the last defence | 11–12, 19 |
| 2 | Provider returns an incomplete snapshot | Missing shows are not marked cancelled; `SyncRun` flagged partial | Provider sends `complete` and `count`; skip removal detection when incomplete | 17–18 |
| 3 | Redis becomes unavailable | API keeps working; tasks resume; no alerts lost | Alerts stored in PostgreSQL first; catch and log `group_send` errors; broker reconnect settings; cache failures fall back to the database | 9, 19–20 |
| 4 | The same Celery task runs twice | Second run creates nothing new | Upserts, unique `event_key`, unique (subscription, event), per-city lock | 19 |
| 5 | First ingestion creates unwanted historical alerts | First sync is a silent baseline; alerts only for events after the watchlist was created | Baseline flag per city; match only subscriptions created before the event | 11, 18 |
| 6 | WebSocket disconnects and reconnects | No alert lost, none shown twice | Reconnect with backoff, fetch `?after_id=`, dedupe by id | 20 |
| 7 | Synthetic provider restarts | Every show keeps its ID | `external_id` hashed from theatre, movie and start time | 16–18 |

Note: a transactional outbox (planned after week 3) gives at-least-once delivery, not exactly-once.
Consumers must stay idempotent either way.

---

## 7. Definition of done for every step

- [ ] Only the requested step was implemented.
- [ ] Migrations created and applied (if models changed).
- [ ] Backend tests pass; the UI still runs if it was touched.
- [ ] Any API change appears in `/api/schema/`.
- [ ] No secrets in code; `.env.example` updated if settings changed.
- [ ] `PROGRESS.md` entry written (full format for backend steps, short format for [UI] steps), status block updated.
- [ ] On a day's last step: `docs/daily/day-NN.md` written.
- [ ] You stopped and asked the developer to review before the next step.

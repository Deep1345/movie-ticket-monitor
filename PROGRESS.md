# Progress
**Current day:** 14b (complete)   **Last completed step:** D14b.S4   **Next step:** D14.S1

---

## D00.S1 — Inspect the existing setup  ✅ Done
**Date:** 2026-12-17

At first this was partial because PostgreSQL was stopped. After approval, PostgreSQL was started with
`brew services start postgresql@17`; the built-in migrations were already applied and `migrate` reported
"No migrations to apply". The findings below describe the repo *before* D00.S2.

**What was done**
- Inspected the Python and Django versions, installed packages, settings, apps, URLs, database config, git state and local tooling.
- Ran `manage.py check`: no issues found.
- Tried `manage.py showmigrations`, which failed with `Connection refused` on `localhost:5432`.

**What exists**

| Item | Found |
| --- | --- |
| Python | 3.13.18 (`.venv/`) |
| Django | 5.2.20 |
| Installed packages | `Django`, `django-environ`, `psycopg` + `psycopg-binary` 3.3.10, `asgiref`, `sqlparse` (matches `requirements.txt`) |
| Project package | `config/` (settings, urls, asgi, wsgi) at the repo root, not under `backend/` |
| Apps | `cinema` (empty `models.py`, `admin.py`, `tests.py`; no migrations; one HTML view `home` with a hardcoded movie list) |
| Templates | `templates/base.html` (empty), `cinema/templates/base.html`, `cinema/templates/cinema/home.html` |
| URLs | `/admin/`, and `/` rendering `cinema/home.html` |
| Database | `ENGINE=postgresql`, `NAME=movie_monitor`, `USER=movie_user`, `HOST=localhost`, `PORT=5432`; only the password comes from env |
| Settings from env | `django-environ` reads `.env`: `DJANGO_SECRET_KEY`, `DB_PASSWORD`. `DEBUG=True` and `ALLOWED_HOSTS=[]` are hardcoded |
| `TIME_ZONE` | `UTC`, `USE_TZ=True` |
| PostgreSQL | `postgresql@17` installed via Homebrew with a data directory, but **the service is stopped** (`pg_isready`: no response) |
| Not installed yet | Redis, Docker, Node/npm (all needed later: Redis on Day 9, Docker on Day 15, Node only if the UI uses it on Day 4) |
| Git | branch `main`, one commit (`3cf2b0b`), pushed to a **private** GitHub repo. Uncommitted: `.gitignore` (new content), `config/settings.py` (secret key and DB password moved to env). Untracked: `IMPLEMENTATION_PLAN.md` |

**Gaps against the plan (section 3)**
1. 🔴 **Secrets are in git history.** `.env` is tracked and was pushed. The first commit also contains the old hardcoded `SECRET_KEY` in `settings.py`. The new `.gitignore` rule does not help, because the file is already tracked.
2. Committed files that should not be in git: `__pycache__/*.pyc`, `.DS_Store`, and an empty `db.sqlite3` (the plan says PostgreSQL only).
3. Layout: the Django project is at the repo root. The plan expects it under `backend/`.
4. App naming: `cinema` exists, while the plan uses `catalog`, `accounts`, `watchlists`, `alerts`, `ingestion` and `core`.
5. API-first: the `home` view and its templates render HTML. The plan says Django renders no HTML except the admin.
6. Settings: the DB name, user, host and port, plus `DEBUG` and `ALLOWED_HOSTS`, are hardcoded. They need to come from env for Docker on Day 15. `import os` is unused.
7. No test tooling: `pytest` and `pytest-django` are not installed and there is no pytest config.
8. No linter is named in the plan, but section 2 says "run linters for anything you touched".
9. `docs/daily/` and `PROGRESS.md` did not exist (this file now does).

**Proposed fixes for D00.S2** (none applied yet; waiting for approval)
1. Run `git rm --cached .env`, then **rotate** `DJANGO_SECRET_KEY` and the `movie_user` DB password, because both are in pushed history (and so is the old hardcoded key). The repo is private, so rotating is enough and history does not need rewriting.
2. Untrack `__pycache__/`, `.DS_Store` and `db.sqlite3`, and delete `db.sqlite3`.
3. Move `manage.py`, `config/`, the app(s) and `requirements.txt` into `backend/`.
4. Rename `cinema` → `catalog`. It has no models and no migrations, so renaming is free now and painful later. Alternatively, keep `cinema` and record the mapping.
5. Remove the `home` view, `cinema/urls.py` and the templates (API-only), then point `/` at nothing until Day 2.
6. Read `DB_NAME`, `DB_USER`, `DB_HOST`, `DB_PORT`, `DEBUG` and `ALLOWED_HOSTS` from env with sensible dev defaults. Drop `import os`. Update `.env.example`.
7. Set `TIME_ZONE = "Asia/Kolkata"` (Indian cinemas). Keep `USE_TZ = True` so the database still stores UTC.
8. Add `pytest` and `pytest-django` with a `pytest.ini` (`DJANGO_SETTINGS_MODULE=config.settings`), plus one smoke test so `pytest` runs green.
9. Linter: add `ruff`. It is not named in the plan, so it needs your OK.
10. Start PostgreSQL (`brew services start postgresql@17`) and confirm `migrate` runs.
11. Commit `IMPLEMENTATION_PLAN.md`, and write `docs/daily/day-00.md`.

**How to verify**
- `.venv/bin/python manage.py check` prints "System check identified no issues".
- `pg_isready -h localhost` currently prints "no response". After starting PostgreSQL it should print "accepting connections", and `python manage.py migrate` should apply the built-in Django migrations.

**Concepts to study**
- **Tracked vs ignored files:** `.gitignore` only affects untracked files. Once a file is committed, you must `git rm --cached` it.
- **Secret rotation:** removing a leaked secret from the repo does not un-leak it. The only real fix is to replace the secret.
- **12-factor config:** settings come from the environment, so the same code runs locally, in Docker and in production.

**Decisions and trade-offs**
- Fixed nothing, as D00.S1 requires. Did not start PostgreSQL either, because that starts a background service on your machine, so I'm asking first.

**Suggestions / follow-ups** (not done)
- `requirements.txt` pins both `psycopg` and `psycopg-binary`. The single line `psycopg[binary]==3.3.10` means the same thing.
- `.gitignore` will later need `.coverage`, `htmlcov/` and `node_modules/`.

---

## D00.S2 — Apply the agreed setup fixes  ✅ Done
**Date:** 2026-12-17

**What was done**
- Stopped tracking `.env`, `.DS_Store`, `__pycache__/*.pyc` and `db.sqlite3` (`git rm --cached`), and deleted `db.sqlite3`.
  **Secrets were not rotated, at your request.** They remain in the history of the first commit (old hardcoded key and `.env`).
- Moved the Django project under `backend/` with `git mv`, so git records renames and keeps file history.
- Renamed the app `cinema` to `catalog` (`CatalogConfig`). It had no models or migrations, so nothing in the DB needed changing.
- Removed the HTML `home` view, `cinema/urls.py` and all templates. The backend now serves only `/admin/` until the API arrives on Day 2.
- Settings now read `DJANGO_DEBUG` (default `False`), `DJANGO_ALLOWED_HOSTS` and `DB_NAME/USER/HOST/PORT` from env. `.env` stays at the repo root.
  `TIME_ZONE = "Asia/Kolkata"`. Removed the unused `import os`.
- Appended `DJANGO_DEBUG=True` to your local `.env` (not a secret). Rewrote `.env.example` with every variable.
- Added `requirements-dev.txt` (`pytest`, `pytest-django`, `ruff`), `pytest.ini`, `pyproject.toml` (ruff config) and two smoke tests.
- Granted `CREATEDB` to the `movie_user` role. pytest-django creates a separate `test_movie_monitor` database and needs this.
- Ran `ruff format` and `ruff check --fix` on the generated Django files (quote style and unused stub imports only).

**Mapping to the plan's layout**
- Repo root is `movie-ticket-monitor/` (the plan says `movie-ticket-monitoring/`). Only the name differs.
- The app is now named `catalog`, matching the plan.
- `.venv/` and `.env` live at the repo root, not inside `backend/`.

**Files**
- `backend/` — created: `manage.py`, `config/`, `catalog/`, `requirements.txt` moved here
- `backend/catalog/apps.py` — changed: `CatalogConfig`
- `backend/catalog/tests.py` — changed: smoke tests (DB is PostgreSQL; admin login page loads)
- `backend/catalog/admin.py`, `backend/catalog/models.py` — changed: unused stub imports removed by ruff
- `backend/config/settings.py` — changed: env-driven settings, `REPO_ROOT/.env`, app rename, no template dirs, time zone
- `backend/config/urls.py` — changed: only `/admin/`
- `backend/requirements-dev.txt`, `backend/pytest.ini`, `backend/pyproject.toml` — created
- `.env.example`, `.gitignore` — changed
- `cinema/views.py`, `cinema/urls.py`, `cinema/templates/`, `templates/`, `db.sqlite3` — deleted
- `docs/daily/day-00.md` — created

**How to verify**
```bash
cd backend
../.venv/bin/pip install -r requirements-dev.txt
../.venv/bin/python manage.py check     # System check identified no issues
../.venv/bin/python manage.py migrate   # No migrations to apply
../.venv/bin/pytest -q                  # 2 passed
../.venv/bin/ruff check . && ../.venv/bin/ruff format --check .   # clean
git check-ignore -v ../.env             # .env is ignored
```
(Or activate the venv once with `source .venv/bin/activate` and drop the `../.venv/bin/` prefix.)

**Concepts to study**
- **`git rm --cached` vs `git rm`:** the first removes a file from the index but keeps it on disk; the second deletes it. That is why `.env` still exists locally.
- **Fail-safe defaults:** `DEBUG` defaults to `False`, so a missing variable in production never exposes debug pages. `SECRET_KEY` and `DB_PASSWORD` have no default, so a missing value fails loudly at startup.
- **Test database isolation:** pytest-django creates `test_<NAME>`, runs migrations, wraps each `django_db` test in a transaction that is rolled back, and drops the database at the end. Your real data is never touched.
- **`USE_TZ` and `TIME_ZONE`:** with `USE_TZ=True`, datetimes are stored in UTC and are timezone-aware. `TIME_ZONE` only controls display and form input.

**Decisions and trade-offs**
- `.env` at the repo root (not `backend/`): Docker Compose (Day 15) reads `.env` from the folder holding `docker-compose.yml`, so one file serves both.
- `requirements.txt` holds runtime packages and `requirements-dev.txt` holds tools. That keeps the production image (Day 15) small. Rejected: a single file, or Poetry/uv (extra tooling the plan does not ask for).
- `pytest.ini` instead of `[tool.pytest.ini_options]` in `pyproject.toml`: both work. A separate file is easier to find when learning.
- Ruff rule set `E, W, F, I, B, DJ, UP`: catches real bugs and Django mistakes without being noisy. Migrations are excluded because they are generated code.
- History not rewritten and secrets not rotated: your choice. Rotation is still recommended before the repo is ever made public or shared.

**Suggestions / follow-ups** (not done)
- Rotate `DJANGO_SECRET_KEY` and the `movie_user` password when convenient (they are in commit `3cf2b0b`).
- `requirements.txt` could use the single line `psycopg[binary]==3.3.10` instead of two lines.
- `brew services start` also starts PostgreSQL at login. Use `brew services stop postgresql@17` if you'd rather start it by hand.

---

## Plan change — human-friendly code with simple comments
**Date:** 2026-12-17

- At the developer's request, added a rule to `IMPLEMENTATION_PLAN.md` section 1: write human-friendly code with simple
  plain-English comments and docstrings, so any file can be read top to bottom and understood.
- Applied it to the Day 0 files: `backend/catalog/apps.py`, `models.py` and `admin.py` now have docstrings and comments.

---

## D01.S1 — Catalogue models  ✅ Done
**Date:** 2026-12-17

**What was done**
- Added an abstract base model `ProviderRecord` with `source`, `external_id`, `updated_at` (`auto_now`) and a
  `UniqueConstraint` on (`source`, `external_id`). All four catalogue models inherit it.
- Added `City` (name, unique `slug`), `Movie` (title, language, certificate, runtime_minutes, release_date),
  `Theatre` (city FK, name, area) and `Showtime` (movie FK, theatre FK, start_time, format, language, price,
  status, seats_left).
- Choices are `TextChoices` enums: `Movie.Certificate` (U/UA/A/S), `Showtime.Format` (2D/3D/IMAX 2D/IMAX 3D/4DX)
  and `Showtime.Status` (available/filling_fast/sold_out/cancelled).
- Added indexes `showtime_theatre_start_idx` (theatre, start_time) and `showtime_movie_start_idx` (movie, start_time).
- Created and applied migration `0001_initial`.

**Files**
- `backend/catalog/models.py` — changed: the four models plus the abstract base, with comments
- `backend/catalog/migrations/0001_initial.py` — created (generated by `makemigrations`)

**How to verify**
```bash
cd backend
../.venv/bin/python manage.py showmigrations catalog     # [X] 0001_initial
../.venv/bin/python manage.py sqlmigrate catalog 0001    # see the UNIQUE constraints, CHECKs and indexes
psql -h localhost -U movie_user movie_monitor -c '\d catalog_showtime'   # the table as PostgreSQL sees it
```
In `manage.py shell`, creating two `City` rows with the same `source` and `external_id` raises `IntegrityError`.
The same `external_id` with a different `source` is allowed, and deleting a city that has theatres raises
`ProtectedError`. All three were checked in a rolled-back transaction during this step.

**Concepts to study**
- **Abstract models and `Meta` inheritance:** shared fields live in one place. Child models must write
  `class Meta(ProviderRecord.Meta)`, or they silently lose the parent's constraints. Constraint names use
  `%(app_label)s_%(class)s` because each name must be unique across the whole database.
- **Database constraints vs Python checks:** `UniqueConstraint` is enforced by PostgreSQL, so it still holds when two
  processes insert at the same moment. A Python "does it exist?" check followed by an insert can race. That is the
  "idempotency everywhere" rule from section 3.1.
- **`on_delete`:** `CASCADE` deletes the children too (showtimes go with their movie or theatre). `PROTECT` refuses the
  delete (a city with theatres can't be removed by accident).
- **Composite indexes:** an index on (`theatre`, `start_time`) serves "this theatre's shows in time order" in one index
  scan. It also serves "WHERE theatre = X" alone (leftmost prefix), but not "WHERE start_time > Y" alone.

**Decisions and trade-offs**
- `City.slug`: not listed in the plan, but needed for URLs and the plan's `--city <slug>` commands (D11.S4, D18.S4).
- `runtime` is named `runtime_minutes`, so the unit is obvious from the name.
- `price` is a `DecimalField(8, 2)` (exact money), not a `FloatField`.
- `source` and `external_id` have no default, so every row must say where it came from, even ones created in the admin.
- `Theatre.city` uses `PROTECT` and the showtime FKs use `CASCADE`. The seed `--reset` (D01.S3) therefore deletes
  showtimes and theatres before cities.
- `TextChoices` stores short codes (`sold_out`) and displays labels (`Sold out`). Choices are only checked by forms
  and the admin, not by the database. A `CheckConstraint` could enforce them; that isn't asked for yet.

**Suggestions / follow-ups** (not done)
- Django automatically indexes every ForeignKey, so `catalog_showtime_movie_id_...` is redundant: the composite
  (movie, start_time) index already covers `movie_id` lookups. Worth seeing on Day 5 with `EXPLAIN`, then dropping
  with `db_index=False`.
- The Day 11 "filling fast" rule ("under 20% of seats left") needs a `total_seats` (capacity) field on `Showtime`,
  which the plan doesn't list. Add it on Day 11, or as part of that Own-it task.
- Possible database checks for later: `price >= 0`, and `status` limited to the four values.

---

## D01.S2 — Catalogue admin  ✅ Done
**Date:** 2026-12-17

**What was done**
- Registered `City`, `Movie`, `Theatre` and `Showtime` with `@admin.register`, each with `list_display`, `list_filter`
  and `search_fields`.
- `CityAdmin`: the slug auto-fills from the name (`prepopulated_fields`).
- `MovieAdmin` and `ShowtimeAdmin`: `date_hierarchy` drill-down by release date or start time.
- `TheatreAdmin` and `ShowtimeAdmin`: `list_select_related`, so the list page JOINs the related tables instead of
  running one query per row.
- `ShowtimeAdmin`: filters by status, format, language and city (`theatre__city`); search by movie title or theatre name;
  `autocomplete_fields` for movie and theatre.

**Files**
- `backend/catalog/admin.py` — changed: four `ModelAdmin` classes with comments

**How to verify**
```bash
cd backend
../.venv/bin/python manage.py createsuperuser      # once, if you don't have an admin user yet
../.venv/bin/python manage.py runserver
# open http://localhost:8000/admin/ -> Catalog -> add a City (watch the slug fill in),
# a Movie, a Theatre, then a Showtime (movie/theatre are search boxes)
```
During this step, all 8 list and add pages, search, a status filter and the autocomplete endpoint returned 200 for a
logged-in superuser (rolled-back transaction). The showtime list ran **9 queries with 1 row and 9 with 5 rows**:
a fixed number, regardless of row count.

**Concepts to study**
- **`ModelAdmin` options:** the admin is configured declaratively. You list field names and Django builds the pages.
- **N+1 queries and `select_related`:** displaying `showtime.theatre` (and its city) per row would otherwise trigger
  1 query for the list plus N for the theatres. `list_select_related` turns that into one JOIN. The same idea comes
  back for the API on Day 2 (`select_related`) and Day 5.
- **Lookups across relations (`theatre__city`, `movie__title`):** double underscores follow foreign keys. This is the same
  syntax as `Showtime.objects.filter(theatre__city__slug="bengaluru")`.

**Decisions and trade-offs**
- `autocomplete_fields` instead of default dropdowns: a dropdown loads every theatre into the page, which gets slow with
  hundreds of rows. Autocomplete requires `search_fields` on the target admin (Movie, Theatre), which is set.
- No custom `fieldsets`: the default edit form shows every editable field, which is enough. `updated_at` (`auto_now`)
  is not editable, so the admin hides it on the form and shows it in the list.
- The remaining 9 queries are fixed costs (session, user, date-hierarchy and filter options, count, the list itself).
  They don't grow with rows.

**Suggestions / follow-ups** (not done)
- `list_filter = ["language"]` on Showtime builds its options from distinct values, which is one extra query on a large
  table. That's fine at this size.

---

## D01.S3 — `seed_data` management command  ✅ Done
**Date:** 2026-12-17

**What was done**
- Added `manage.py seed_data [--reset] [--seed N]` (default seed 42). It creates 5 cities, 12 fictional movies,
  30 fictional theatres (6 per city, in real neighbourhoods) and **1,680 showtimes** for today plus the next 6 days.
  Each theatre plays 4 movies, each in 2 of 5 fixed time slots per day.
- All rows get `source="seed"`. `--reset` deletes only seed rows, children first (Theatre.city is `PROTECT`).
- Without `--reset`, if seed data exists, the command stops with a `CommandError` instead of hitting the unique constraint.
- All randomness comes from one `random.Random(seed)`, and every `external_id` is built from stable parts
  (`show-theatre-bengaluru-1-movie-09-202612171000`).
- Everything runs inside `transaction.atomic()`, and rows are inserted with `bulk_create`.

**Files**
- `backend/catalog/management/__init__.py`, `backend/catalog/management/commands/__init__.py` — created (make them packages)
- `backend/catalog/management/commands/seed_data.py` — created: the command

**How to verify**
```bash
cd backend
../.venv/bin/python manage.py seed_data --reset --seed 42
# Seeded 5 cities, 12 movies, 30 theatres and 1680 showtimes (seed=42).
../.venv/bin/python manage.py seed_data          # CommandError: Seed data already exists...
```
During this step, a fingerprint (hash of every seed row, excluding database IDs and `updated_at`) was identical for two
`--seed 42` runs and different for `--seed 7`. The 10:00 slot is stored as 04:30 UTC, which is correct for IST (UTC+5:30).
Data is currently seeded with 42, so you can browse it in the admin. Spread: 1,413 available, 230 filling fast,
8 sold out, 29 cancelled.

**Concepts to study**
- **Custom management commands:** a `Command(BaseCommand)` class in `<app>/management/commands/<name>.py`.
  `add_arguments` declares options (argparse) and `handle` does the work. Raise `CommandError` for clean failures.
- **Deterministic randomness:** `random.Random(seed)` is a private generator, so its sequence depends only on the seed and
  the order of calls. Iterating fixed lists (never sets or unordered queries) keeps that order stable.
- **`bulk_create`:** one INSERT for many rows instead of one per row (here 1,680 rows → 4 queries with `batch_size=500`).
  The trade-off: it skips `save()` and signals. On PostgreSQL it still returns the new primary keys, which is why
  `theatres` can be used as FKs right after.
- **Aware datetimes:** `datetime.combine(date, time, tzinfo=Asia/Kolkata)` creates "10:00 in India". PostgreSQL stores
  it as UTC, and Django converts it back for display.

**Decisions and trade-offs**
- "Same seed gives the same data" holds **for the same day**: dates are relative to today, so the showtimes always cover
  the coming week. A `--start-date` option would make it fully fixed; that isn't needed yet. The D01.S4 test compares
  two runs on the same day.
- Refuse instead of upsert when data exists: simpler and explicit. Upserting (`update_or_create` or
  `bulk_create(update_conflicts=True)`) is the right tool for ingestion on Day 18, not for a reset-able seed.
- Status here is a simple seed-only rule (0 seats → sold out, under 30 → filling fast, 2% cancelled). The real
  status rules belong in `alerts/services.py` (Day 11).
- Fictional movie and theatre names, so nothing looks like real ticketing data.

**Suggestions / follow-ups** (not done)
- Showtimes include earlier today (already in the past). The API on Day 2 may want to hide past shows by default.

---

## D01.S4 — Model and seed tests  ✅ Done
**Date:** 2026-12-17

**What was done**
- Turned `catalog/tests.py` into a `catalog/tests/` package (`git mv`, so the smoke tests keep their history).
- Added fixtures in `conftest.py` (`city`, `movie`, `theatre`, `showtime`) built with plain `objects.create`
  (factory_boy comes on Day 6).
- `test_models.py` (21 tests):
  - (`source`, `external_id`) duplicates are rejected and other sources allowed, for all 4 models via `parametrize`
  - unique slug, and the `seats_left >= 0` check
  - `PROTECT` and `CASCADE` delete rules
  - defaults, exact `Decimal` price, `auto_now`
  - `__str__` of every model, including showtime times shown in IST while stored in UTC
  - all models registered in the admin
- `test_seed_data.py` (5 tests): exact counts (5/12/30/1,680), same seed gives an identical snapshot, a different seed
  gives different showtimes, running twice without `--reset` fails cleanly, and `--reset` keeps non-seed rows.
- Wrote `docs/daily/day-01.md`.

**Files**
- `backend/catalog/tests/__init__.py`, `backend/catalog/tests/conftest.py` — created
- `backend/catalog/tests/test_models.py`, `backend/catalog/tests/test_seed_data.py` — created
- `backend/catalog/tests/test_smoke.py` — moved from `catalog/tests.py`, docstring updated
- `docs/daily/day-01.md` — created

**How to verify**
```bash
cd backend
../.venv/bin/pytest -v          # 28 passed
../.venv/bin/pytest -v -k seed  # only the seed command tests
```

**Concepts to study**
- **pytest fixtures and `conftest.py`:** tests name what they need as arguments, and fixtures can build on each other.
  The `db` fixture (or `pytestmark = pytest.mark.django_db`) is what allows database access.
- **`parametrize`:** one test function runs once per input. Here it covers the unique constraint on all four models without
  copy-paste.
- **Testing database errors in PostgreSQL:** after an `IntegrityError`, PostgreSQL aborts the whole transaction.
  Wrapping the failing statement in `transaction.atomic()` creates a savepoint, so only that part is rolled back.
- **`call_command`:** runs a management command from Python, exactly as `manage.py` would, so commands are easy to test.

**Decisions and trade-offs**
- Determinism is tested by comparing two full snapshots of the data, not by checking a few hand-picked rows. That catches
  any accidental source of randomness. IDs and `updated_at` are excluded because they legitimately differ between runs.
- Seed tests run the real command (1,680 rows), which takes about 1 second in total. That's fine; it can move to a
  `slow` marker later if it grows.
- The admin-registration test is a small guard for D01.S2, which would otherwise have no test.

**Suggestions / follow-ups** (not done)
- None.

---

## D02.S1 — DRF, django-filter and drf-spectacular  ✅ Done
**Date:** 2026-12-18

**What was done**
- Installed and pinned `djangorestframework==3.18.3`, `django-filter==26.2` and `drf-spectacular==0.30.0` in `requirements.txt`.
- Added them to `INSTALLED_APPS`, with comments saying what each is for.
- Added a `REST_FRAMEWORK` settings block:
  - global `PageNumberPagination`, `PAGE_SIZE = 20`
  - `DjangoFilterBackend` as the default filter backend
  - JSON-only renderer
  - drf-spectacular's `AutoSchema`
- Added `SPECTACULAR_SETTINGS` (title, description, version).
- Routed `/api/schema/` (OpenAPI schema) and `/api/docs/` (Swagger UI).
- Added 4 tests in `backend/config/tests/test_api_docs.py`.

**Files**
- `backend/requirements.txt` — changed: three new packages
- `backend/config/settings.py` — changed: `INSTALLED_APPS`, `REST_FRAMEWORK`, `SPECTACULAR_SETTINGS`
- `backend/config/urls.py` — changed: schema and docs routes
- `backend/config/tests/__init__.py`, `backend/config/tests/test_api_docs.py` — created

**How to verify**
```bash
cd backend
../.venv/bin/pip install -r requirements-dev.txt
../.venv/bin/python manage.py spectacular --validate --fail-on-warn   # prints the schema, exit code 0
../.venv/bin/pytest -q                                                 # 32 passed
../.venv/bin/python manage.py runserver
# http://localhost:8000/api/docs/    -> Swagger UI (no endpoints listed yet; they arrive in D02.S2)
# http://localhost:8000/api/schema/  -> downloads the YAML schema
```

**Concepts to study**
- **DRF global settings:** `REST_FRAMEWORK` holds the defaults for every API view (pagination, filters, renderers, auth).
  A view overrides one by setting the matching attribute, e.g. `pagination_class = None`.
- **Pagination:** `PageNumberPagination` wraps lists as `{"count", "next", "previous", "results"}`. It runs a
  `COUNT(*)` plus a `LIMIT 20 OFFSET n` query. The alternative, `CursorPagination`, is faster on huge tables but
  can't jump to page N.
- **OpenAPI:** a standard, machine-readable description of an API. drf-spectacular builds it by inspecting views and
  serializers, so the docs can't drift from the code. Swagger UI is just a web page that renders it.
- **Renderers:** a renderer turns the view's Python data into bytes (JSON here). The browsable API is DRF's HTML renderer.

**Decisions and trade-offs**
- JSON-only renderer instead of DRF's browsable API: it matches "the backend renders no HTML except the admin", and
  Swagger UI covers interactive exploration. To re-enable the browsable API in development, add
  `rest_framework.renderers.BrowsableAPIRenderer` to `DEFAULT_RENDERER_CLASSES`.
- Schema and docs routes live in `config/urls.py`, because they belong to the whole API, not to one app.
- The schema is checked with `--validate --fail-on-warn` in a test, so a serializer that confuses drf-spectacular
  fails CI instead of silently producing wrong docs.
- Authentication and permissions are left at DRF's defaults (session + basic auth, `AllowAny`). Day 3 sets them deliberately.

**Suggestions / follow-ups** (not done)
- Swagger UI loads its JavaScript and CSS from a CDN (jsDelivr), so `/api/docs/` needs internet access. The
  `drf-spectacular-sidecar` package serves them locally; that's a new dependency, so only if you want it.

---

## D02.S2 — Catalogue serializers and read-only viewsets  ✅ Done
**Date:** 2026-12-18

**What was done**
- Serializers:
  - `CitySerializer` (id, name, slug)
  - `MovieSerializer` (id, title, language, certificate, runtime_minutes, release_date)
  - `TheatreSerializer` (id, name, area, nested `city`)
- Filters (django-filter):
  - `MovieFilter`: `?city=<slug>` (movies with an **upcoming, non-cancelled** showtime in that city) and `?language=` (case-insensitive)
  - `TheatreFilter`: `?city=<slug>`
- Viewsets:
  - `CityViewSet`: list only, as in the contract
  - `MovieViewSet`: list and detail, plus `SearchFilter` for `?search=` on the title
  - `TheatreViewSet`: list and detail, with `select_related("city")`
- Routes with a `SimpleRouter`, mounted at `/api/`.

**Files**
- `backend/catalog/serializers.py` — created
- `backend/catalog/filters.py` — created
- `backend/catalog/views.py` — created
- `backend/catalog/urls.py` — created: router
- `backend/config/urls.py` — changed: `path("api/", include("catalog.urls"))`

**How to verify**
```bash
cd backend
../.venv/bin/python manage.py seed_data --reset          # fresh data (dates start today)
../.venv/bin/python manage.py runserver
curl -s localhost:8000/api/cities/
curl -s 'localhost:8000/api/movies/?city=mumbai&language=hindi'
curl -s 'localhost:8000/api/movies/?search=night'
curl -s 'localhost:8000/api/theatres/?city=chennai'
curl -s 'localhost:8000/api/theatres/?page=2'
# or try them all in Swagger UI: http://localhost:8000/api/docs/
```
Checked against the seed data:
- cities 5; movies 12; `?language=hindi` 4; `?search=night` gives "Kaveri Nights" and "Midnight in Old Delhi"
- `?city=mumbai` returns 12 movies with no duplicates; `?city=atlantis` returns 0
- theatres 30, split into pages of 20 + 10 with a `next` link; `?city=chennai` returns 6
- unknown id → 404; POST → 405
- **Every list ran exactly 2 queries** (COUNT + SELECT), including theatres with their nested city.

**Concepts to study**
- **Serializer → JSON:** a `ModelSerializer` reads field types from the model. Nesting a serializer as a field
  (`city = CitySerializer()`) embeds the related object instead of its id.
- **Viewsets, mixins and routers:** `ReadOnlyModelViewSet` = list + retrieve. A `GenericViewSet` with only
  `ListModelMixin` gives list alone. The router turns each viewset into URL patterns, and unsupported methods get 405.
- **`select_related`:** a SQL JOIN for foreign keys, so the nested city is loaded in the same query (no N+1).
- **Filtering across relations, one `.filter()` vs two:** conditions inside one `.filter()` on a multi-valued relation
  must match the *same* related row. Separate `.filter()` calls can match *different* rows. `distinct()` removes the
  duplicate movies the JOIN produces.

**Decisions and trade-offs**
- `?city=` takes the slug, not the numeric id: readable, stable URLs (`?city=bengaluru`), consistent with `--city <slug>`
  commands later.
- "Showing in a city" means **an upcoming, non-cancelled showtime** (start ≥ now, status not `cancelled`).
  Sold-out shows still count: the movie is playing, and users may want an alert when seats come back.
  (Changed after review: the first version counted cancelled shows.)
- Cancelled shows are excluded with `showtimes__status__in=SHOWING_STATUSES`, **not** `~Q(showtimes__status="cancelled")`.
  On a multi-valued relation, Django turns a negated condition into a subquery meaning "the movie has no cancelled
  showtime at all". Checked: a movie with one cancelled and one sold-out show in Pune is listed by the fix, but the
  `~Q` version hides it.
- `JOIN + distinct()` instead of an `Exists(...)` subquery: the most common way to write it. `Exists` avoids
  DISTINCT and is often faster on big tables; Day 5 is a good place to compare their query plans.
- `SimpleRouter` (no `/api/` root page), so other apps can add their own routers later without clashing.
- Internal fields (`source`, `external_id`, `updated_at`) are not exposed.
- Permissions are not set yet: Day 3 marks these views `AllowAny` explicitly.

**Suggestions / follow-ups** (not done)
- 404s currently look like `{"detail": "No Movie matches the given query."}`. Day 6 gives all errors one consistent shape.
- `/api/cities/` returns at most 5 rows but is still paginated (the contract says all lists are). Movie and theatre
  counts are added on Day 5.

---

## D02.S3 — Showtimes endpoint  ✅ Done
**Date:** 2026-12-18

**What was done**
- `GET /api/showtimes/` (list only, as in the contract) via `ShowtimeViewSet`. It lists **only showtimes that haven't
  started yet** (`get_queryset()` filters `start_time >= now`). Changed after review: the first version included past shows.
- `ShowtimeSerializer`: id, start_time, format, language, price, status, seats_left, plus a nested `movie` summary
  (`MovieSummarySerializer`: id, title, certificate, runtime_minutes) and `theatre` summary
  (`TheatreSummarySerializer`: id, name, area, city slug via `SlugRelatedField`).
- `ShowtimeFilter`:
  - `?city=<slug>`; `?movie=<id>` and `?theatre=<id>` (`NumberFilter`)
  - `?date=YYYY-MM-DD` (`start_time__date`, evaluated in Indian time)
  - `?format=` (`ChoiceFilter`: invalid values give 400)
  - `?language=` is left for the developer's Own-it task.
- Queryset: `select_related("movie", "theatre__city").order_by("start_time", "id")`.
- **Settings change:** `REST_FRAMEWORK["URL_FORMAT_OVERRIDE"] = None`. DRF reserves `?format=` for choosing the response
  format, so `?format=IMAX_2D` returned 404. Disabling it lets the contract's `format` filter work. The schema test now
  asks for JSON with an `Accept` header instead of `?format=json`.

**Files**
- `backend/catalog/serializers.py` — changed: `MovieSummarySerializer`, `TheatreSummarySerializer`, `ShowtimeSerializer`
- `backend/catalog/filters.py` — changed: `ShowtimeFilter`
- `backend/catalog/views.py` — changed: `ShowtimeViewSet`
- `backend/catalog/urls.py` — changed: `showtimes` route
- `backend/config/settings.py` — changed: `URL_FORMAT_OVERRIDE`
- `backend/config/tests/test_api_docs.py` — changed: schema test uses the `Accept` header

**How to verify**
```bash
cd backend
../.venv/bin/python manage.py seed_data --reset   # dates start today
../.venv/bin/python manage.py runserver
curl -s 'localhost:8000/api/showtimes/?city=delhi&date=2026-12-19'
curl -s 'localhost:8000/api/showtimes/?format=IMAX_2D'
curl -s 'localhost:8000/api/showtimes/?format=8K'     # 400 with the valid choices
```
Checked against the seed data:
- 1,680 showtimes, 20 per page
- `?city=delhi&date=<tomorrow>` returned 48, all in Delhi and all on that date
- `?format=IMAX_2D` returned 167, all IMAX_2D; `?format=json` gives 400; unknown movie id gives an empty list; a bad date gives 400
- pages 1–3 for Mumbai: 60 rows, no repeats
- **2 queries per request** at page size 1, page size 20, and with all filters combined
- a show at 00:30 IST on 20 Dec (stored as 19:00 UTC on 19 Dec) is returned for `?date=2026-12-20`, not for the 19th.

**Concepts to study**
- **`select_related` across two hops:** `"theatre__city"` JOINs theatre, then city. One query loads everything the nested
  serializers print, so the query count doesn't grow with the page size.
- **Stable ordering for pagination:** `LIMIT/OFFSET` over a non-unique sort key can return ties in any order, so a row
  can repeat or vanish between pages. A unique tie-breaker (`id`) fixes it.
- **`__date` and time zones:** with `USE_TZ=True`, Django converts `start_time` to the current time zone (Asia/Kolkata)
  in SQL before taking the date, so dates mean what an Indian user expects.
- **Reserved query parameters:** frameworks claim some names (`format` in DRF, `page` for pagination, `search` for
  `SearchFilter`). Check for clashes before choosing a filter name.

**Decisions and trade-offs**
- Summary serializers for nested movie and theatre: smaller responses, and only the fields a showtime list needs.
- `NumberFilter` for movie and theatre: an unknown id returns an empty list with no extra query. `ModelChoiceFilter`
  would validate the id (400) at the cost of one more query.
- `price` stays a string (`"190.00"`), which is DRF's default for decimals. It keeps exact money values in JSON, where
  numbers are usually parsed as floats.
- `URL_FORMAT_OVERRIDE = None` instead of renaming the filter: the contract says `format`, and we only serve JSON
  anyway. Clients use `Accept` headers instead.
- **Past showtimes are hidden**: users can't book them. The filter is in `get_queryset()`, not in the class-level
  `queryset`, because the class body runs once at server start, so `timezone.now()` there would be frozen. Checked:
  at 10:51 IST, the 47 shows at 10:00 today were gone (1,633 of 1,680 listed, the first at 13:15), still 2 queries.
- **Cancelled upcoming showtimes are still listed**, with `status: "cancelled"`, so users can see that a show they
  were watching was cancelled. (Movies' `?city=` filter, by contrast, ignores cancelled shows when deciding whether a
  movie is showing.)

**Suggestions / follow-ups** (not done)
- Day 5's `explain_query` will measure this exact query (showtimes filtered by city and date, ordered by start_time).

---

## D02.S4 — Catalogue API tests  ✅ Done
**Date:** 2026-12-18

**What was done**
- Added `catalog/tests/test_api.py` with **37 tests** covering all four catalogue endpoints.
  - **Every list endpoint** has a `django_assert_num_queries(2)` test with rows spread over several movies, theatres
    and cities (cities, movies, movies `?city=`, theatres, showtimes).
  - Cities: the pagination envelope, 25 rows giving pages of 20 + 5, and no detail route (not in the contract).
  - Movies: fields, detail and 404, `?search=`, `?language=` (any case). Under `?city=` (a test class): upcoming only,
    past excluded, cancelled-only excluded, sold-out counted, the `~Q` regression, both conditions on the *same*
    showtime, no duplicates, unknown city.
  - Theatres: nested city, `?city=`, detail and 404.
  - Showtimes: response shape (IST `+05:30`, price as a string), past hidden, cancelled upcoming listed, `?city=`,
    `?movie=` + `?theatre=`, `?format=`, invalid format → 400, `?date=` uses the Indian date, stable order on ties.
  - All four endpoints: POST → 405.
- Added an `api_client` fixture (DRF `APIClient`) to `conftest.py`.
- Removed the settings-only `test_lists_are_paginated_by_20` from `config/tests/`: the real pagination test replaces it.
- **Checked that the tests catch real bugs:** removing `select_related` from showtimes failed exactly
  `test_showtimes_list_query_count`, and removing the hide-past-shows filter failed exactly `test_past_showtimes_are_hidden`.
  The code was restored afterwards.
- Wrote `docs/daily/day-02.md`.

**Files**
- `backend/catalog/tests/test_api.py` — created
- `backend/catalog/tests/conftest.py` — changed: `api_client` fixture
- `backend/config/tests/test_api_docs.py` — changed: removed the redundant settings test
- `docs/daily/day-02.md` — created

**How to verify**
```bash
cd backend
../.venv/bin/pytest -q                              # 68 passed
../.venv/bin/pytest -q catalog/tests/test_api.py -k query_count   # just the N+1 guards
```

**Concepts to study**
- **`django_assert_num_queries`:** a pytest-django fixture that fails the test if the block runs a different number of
  SQL queries. It's the automatic guard against N+1, and it only proves something if the data has **several rows with
  different related objects**.
- **Time-relative test data:** the API hides past shows, so tests build times from `timezone.localdate()` and `now()`.
  Hard-coded dates are a classic "tests pass today, fail next month" bug.
- **Regression tests:** `test_one_cancelled_show_does_not_hide_the_movie` locks in the fix from review, so a future
  refactor to `~Q(...)` fails immediately.
- **Checking the tests themselves (mutation testing, by hand):** break the code on purpose and confirm a test fails.
  A test that never fails proves nothing.

**Decisions and trade-offs**
- Small `make_*` helper functions in the test file instead of factory_boy, which arrives on Day 6 as planned. They
  use a running counter so `external_id`s never collide.
- The older fixed-date `showtime` fixture is kept for the model tests (which don't care about past or future). All
  API tests use relative times.
- Tests assert on ids and exact values rather than only on counts, so a filter that returns the *wrong* rows fails,
  not just one that returns the wrong number of rows.

**Suggestions / follow-ups** (not done)
- The fixed-date `showtime` fixture in `conftest.py` (20 Dec 2026) is fine for model tests, but anyone reusing it in an
  API test would see it disappear after that date. Day 6's factories should default to relative times.

---

## D03.S1 — Accounts app, custom User, DRF auth defaults  ✅ Done
**Date:** 2026-12-18

**What was done**
- Created the `accounts` app with a **custom `User(AbstractUser)`** (no extra fields yet), registered in the admin with
  Django's `UserAdmin`. `AUTH_USER_MODEL = "accounts.User"`. This was the developer's choice, following Django's
  recommendation for new projects.
- **Reset the dev database** to switch user models: dropped and recreated `movie_monitor` (owner `movie_user`), ran all
  migrations (`accounts.0001_initial` is new), and re-seeded with seed 42. The old superuser is gone; run
  `createsuperuser` again.
- DRF defaults in `REST_FRAMEWORK`: `DEFAULT_AUTHENTICATION_CLASSES = [SessionAuthentication]` (Basic auth removed) and
  `DEFAULT_PERMISSION_CLASSES = [IsAuthenticated]`.
- All 4 catalogue viewsets now set `permission_classes = [AllowAny]` explicitly.
- Added 8 tests in `accounts/tests/test_setup.py`.

**Files**
- `backend/accounts/__init__.py`, `apps.py`, `models.py`, `admin.py`, `migrations/0001_initial.py`, `tests/__init__.py`,
  `tests/test_setup.py` — created
- `backend/config/settings.py` — changed: `accounts` app, `AUTH_USER_MODEL`, auth and permission defaults
- `backend/catalog/views.py` — changed: explicit `AllowAny` on every viewset

**How to verify**
```bash
cd backend
../.venv/bin/python manage.py createsuperuser   # the old one was removed by the reset
../.venv/bin/pytest -q                          # 76 passed
../.venv/bin/python manage.py runserver
# /admin/ -> "Accounts > Users" now (was "Authentication and Authorization > Users")
# /api/cities/, /api/movies/, /api/theatres/, /api/showtimes/, /api/docs/ still work without logging in
```
Checked: removing `AllowAny` from `CityViewSet` made 5 tests fail (4 API tests got 403, plus the explicit-permission
test). It was restored afterwards.

**Concepts to study**
- **Custom user model:** `AUTH_USER_MODEL` must be set before the first migration that references users. Refer to it
  as `settings.AUTH_USER_MODEL` in ForeignKeys and with `get_user_model()` in code, never by importing `User` directly
  from another app.
- **Authentication vs permission:** authentication answers *who* is calling (`request.user`, from the session cookie).
  Permission answers *may they* (`IsAuthenticated`, `AllowAny`, and later "is the owner"). DRF runs them in that order.
- **Secure by default:** with `IsAuthenticated` as the default, forgetting `permission_classes` makes a new endpoint
  too private (visible immediately in testing), never accidentally public.
- **401 vs 403 in DRF:** DRF returns 401 only if the authentication class can send a `WWW-Authenticate` challenge
  header. `SessionAuthentication` can't, so unauthenticated requests get **403**.

**Decisions and trade-offs**
- Custom `User` with no fields instead of a separate `Profile` model: zero cost now, and any future field (phone number,
  preferred city) is a normal migration.
- Session auth only (no tokens or JWT): the plan's choice. The browser UI shares an origin with the API (via the dev
  proxy), so the session cookie plus CSRF works for both HTTP and, on Day 20, WebSocket.
- drf-spectacular's schema and Swagger views stay public; they use their own `SERVE_PERMISSIONS` setting
  (default `AllowAny`), not the DRF default.

**Suggestions / follow-ups** (not done)
- **For D03.S2:** the contract says `GET /api/auth/me/` returns **401** when logged out, but with `SessionAuthentication`
  DRF returns **403** (see "401 vs 403" above). D03.S2 needs a small change to return 401, for example a
  `SessionAuthentication` subclass whose `authenticate_header()` returns a value. I'll propose it in that step's plan.

---

## D03.S2 — Auth endpoints: csrf, register, login, logout, me  ✅ Done
**Date:** 2026-12-18

**What was done**
- `GET /api/auth/csrf/`: sets the `csrftoken` cookie (`ensure_csrf_cookie`).
- `POST /api/auth/register/`: creates the user with `create_user()`, after checking Django's `AUTH_PASSWORD_VALIDATORS`,
  then **logs them in** → 201 with `{id, username, email}`.
- `POST /api/auth/login/`: `authenticate()`, then `login()` → 200 with the user. A wrong password and an unknown user
  get the same `"Invalid username or password."`.
- `POST /api/auth/logout/` → 204 (safe when already logged out).
- `GET /api/auth/me/` → the user, or **401** when logged out.
- **401 vs 403:** added `SessionAuthenticationWith401` (`accounts/authentication.py`), which returns a `WWW-Authenticate`
  header, so DRF answers 401 for "not logged in". It's now the default authentication class. CSRF failures and
  permission denials stay 403.
- **CSRF on register, login and logout:** DRF only enforces CSRF for already-authenticated sessions, so these views call
  `check_csrf()` (DRF's own `enforce_csrf`) explicitly. This blocks "login CSRF".
- `accounts/schema.py`: a drf-spectacular extension so the docs recognise the new auth class. Without it,
  `--fail-on-warn` failed, which is the schema test doing its job. Registered in `AccountsConfig.ready()`.
- The D03.S1 test now expects 401 plus the `WWW-Authenticate` header (it expected 403).

**Files**
- `backend/accounts/authentication.py` — created: `SessionAuthenticationWith401`
- `backend/accounts/serializers.py` — created: `UserSerializer`, `RegisterSerializer`, `LoginSerializer`
- `backend/accounts/views.py` — created: `CsrfView`, `RegisterView`, `LoginView`, `LogoutView`, `MeView`, `check_csrf()`
- `backend/accounts/urls.py` — created
- `backend/accounts/schema.py` — created: `SessionWith401Scheme`
- `backend/accounts/apps.py` — changed: `ready()` imports the schema extension
- `backend/accounts/tests/test_setup.py` — changed: 403 → 401
- `backend/config/settings.py` — changed: default authentication class
- `backend/config/urls.py` — changed: `include("accounts.urls")`

**How to verify**
```bash
cd backend && ../.venv/bin/python manage.py runserver
# in another terminal; -c/-b keep cookies in a file, like a browser would
curl -s -c jar -b jar localhost:8000/api/auth/me/                    # 401
curl -s -c jar -b jar localhost:8000/api/auth/csrf/                  # sets csrftoken
TOKEN=$(awk '/csrftoken/ {print $7}' jar)
curl -s -c jar -b jar -H "X-CSRFToken: $TOKEN" -H "Content-Type: application/json" \
     -d '{"username":"asha","email":"asha@example.com","password":"kaveri-nights-2026"}' \
     localhost:8000/api/auth/register/                               # 201
curl -s -c jar -b jar localhost:8000/api/auth/me/                    # 200 {"id":..,"username":"asha",..}
```
(The full curl walkthrough goes in `docs/daily/day-03.md` in D03.S3.)
Checked with `Client(enforce_csrf_checks=True)`:
- logged-out `me` → 401 with `WWW-Authenticate`
- register without a token → 403 "CSRF cookie not set"
- weak password → 400 with 3 messages; password too similar to the username → 400
- register → 201 and the session cookie is set; `me` → 200
- logout without a token → 403, with a token → 204; then `me` → 401
- duplicate username → 400; wrong password and unknown user → the same 400
- login → 200; GET on login → 405; the catalogue is still public.

**Concepts to study**
- **Session login:** `login()` stores the user id in a server-side session (the `django_session` table) and sends a
  `sessionid` cookie. On later requests, `SessionMiddleware` and `AuthenticationMiddleware` turn that cookie back into
  `request.user`. `login()` also rotates the session id and CSRF token (protection against session fixation).
- **CSRF (double submit):** the browser sends cookies to our site automatically, even from requests triggered by another
  site. A CSRF attack abuses that. The defence: a POST must also send the `csrftoken` cookie's value in the
  `X-CSRFToken` header, which another site can't read, so it can't copy it.
- **Login CSRF:** without a CSRF check on login, a malicious page can log your browser into the attacker's account,
  and anything you then do (or save) goes to them. That's why logged-out endpoints check CSRF too.
- **Password hashing and validators:** `create_user()` / `set_password()` store a salted PBKDF2 hash, never the
  password. `AUTH_PASSWORD_VALIDATORS` are Django's rules; DRF doesn't run them unless you call `validate_password()`.

**Decisions and trade-offs**
- Register logs the user in: one request instead of two for the UI. The alternative (register, then login) is
  equally valid.
- `APIView` classes with `@extend_schema` instead of a viewset: these are actions, not a resource with list/detail,
  so a viewset and router would be the wrong shape.
- A wrong password and an unknown username share one message, to avoid revealing which usernames exist. (Register's
  "username already exists" still reveals it, which is normal and unavoidable for sign-up.)
- `WWW-Authenticate: Session realm="api"` isn't an official scheme. Some APIs avoid sending a non-standard header and
  override `permission_denied()` instead; the subclass is smaller and has the same effect.
- Login attempts aren't rate-limited yet: that's Day 6 (throttling, with a stricter rate on login).

**Suggestions / follow-ups** (not done)
- Swagger UI's "Try it out" can't send the `X-CSRFToken` header by itself, so POSTs from `/api/docs/` get 403. That's
  fine for now (the UI and curl work). It's fixable later with a small Swagger UI request interceptor.
- Email is optional and not unique. Make it required or unique if you ever want "log in with email" or password reset.

---

## D03.S3 — Auth API tests and curl walkthrough  ✅ Done
**Date:** 2026-12-18

**What was done**
- Added `accounts/tests/test_auth_api.py` with **26 tests** (34 accounts tests in total), all using
  `APIClient(enforce_csrf_checks=True)` through a `browser` fixture.
  - **Login:** creates a `django_session` row holding the user's id; switches to a new session id (session fixation);
    rotates the CSRF token (the old token gets 403); wrong password and unknown user give the same message; an inactive
    user can't log in; missing fields → 400; GET → 405.
  - **Me:** 401 with `WWW-Authenticate` when logged out; the user's data when logged in.
  - **CSRF:** a POST with no token or a wrong token → 403 on register, login and logout. A logged-in POST without a
    token → 403 (the user stays logged in). A login-CSRF attempt is blocked.
  - **Register:** 201, password hashed, logged in, password never in the response; weak password, too-similar
    password, taken username and missing fields → 400.
  - **Logout:** deletes the session row, then `me` → 401; logging out while logged out → 204.
- **Checked that the tests can fail:** removing `check_csrf()` from `LoginView` failed 3 tests. It was restored.
- Ran the curl cookie-jar walkthrough against a real dev server (port 8765, stopped afterwards): 401 → cookie →
  403 → 201 → 200 → 204 → 401 → 200. The demo user was deleted afterwards.
- Wrote `docs/daily/day-03.md`, including the curl walkthrough.

**Files**
- `backend/accounts/tests/test_auth_api.py` — created
- `docs/daily/day-03.md` — created

**How to verify**
```bash
cd backend
../.venv/bin/pytest -q             # 102 passed
../.venv/bin/pytest -q accounts -v # the 34 accounts tests by name
```
Then follow the curl walkthrough in `docs/daily/day-03.md`, section 2.

**Concepts to study**
- **`enforce_csrf_checks=True`:** without it, Django's test clients skip CSRF and every CSRF test passes, even with
  no protection at all.
- **Asserting on the database, not just the response:** `Session.objects.get(...).get_decoded()["_auth_user_id"]`
  proves login really created a server-side session for the right user.
- **`parametrize` with `ids`:** readable test names such as `[wrong password]` and `[unknown user]`.

**Decisions and trade-offs**
- The fixture is named `browser` rather than `client`, so it doesn't silently replace pytest-django's `client` fixture.
- CSRF tests cover each POST endpoint separately (via `parametrize`). A missing check on one endpoint can't hide
  behind the others.

**Suggestions / follow-ups** (not done)
- None.

---

## D04.S1 — [UI] Catalogue pages  ✅ Done
**Built:** Vite + React 19 + React Router 8 app in `frontend/`, with a dev proxy for `/api` and `/ws` to Django
(`changeOrigin: false`, so Django's CSRF Origin check passes; the target is overridable with `BACKEND_URL`).
Pages: city picker, movies in a city (title search in the URL, plus the city's theatres), movie showtimes (grouped by
date then theatre, status badges, city/date/format filters in the URL), theatre page (grouped by date then movie).
A "Synthetic data" label is in the header. Node.js 26 was installed with Homebrew.
Showtimes have no language filter yet: the API doesn't support `?language=` until the Day 2 Own-it task.
**Files:** `frontend/package.json`, `vite.config.js`, `src/main.jsx`, `src/api.js`, `src/format.js`, `src/useApi.js`,
`src/components/*`, `src/pages/*`, `src/styles.css`.
**Run:** `cd backend && ../.venv/bin/python manage.py runserver` and, in a second terminal,
`cd frontend && npm install && npm run dev` → http://localhost:5173

---

## D04.S2 — [UI] Login, register, logout  ✅ Done
**Built:** login and register forms that show the API's field and form errors; logout. The header shows the current
user (from `/api/auth/me/`), with log in / register links when logged out. `<RequireAuth>` sends logged-out visitors to
`/login?next=…` and returns them afterwards (only same-site `next` paths are allowed). `/account` is the first
protected page. `apiPost()` sends the `X-CSRFToken` header, fetching `/api/auth/csrf/` first if needed and re-reading
the cookie each time (Django rotates it at login). Wrote `docs/daily/day-04.md`.
**Files:** `frontend/src/auth.jsx`, `src/api.js` (`apiPost`), `src/components/Layout.jsx`, `src/components/FormErrors.jsx`,
`src/pages/LoginPage.jsx`, `src/pages/RegisterPage.jsx`, `src/pages/AccountPage.jsx`, `src/main.jsx`, `src/styles.css`.
**Run:** as in D04.S1 → http://localhost:5173/login

---

## UI redesign — [UI] Dark/light themes and polish (extra, not a plan step)  ✅ Done
**Built:** full visual redesign at the developer's request.
- Dark and light themes with a header toggle, remembered in `localStorage`; the first visit follows the OS setting.
  An inline script in `index.html` applies the theme before the first paint.
- Generated gradient "posters" per movie title (deterministic; the API has no images).
- Home hero, city cards, a poster grid, theatre cards, a cinematic movie banner, a booking-style date strip, status-coloured
  showtime pills with a legend, skeleton loaders, empty states, an auth card with a poster wall, a profile card, and
  a sticky frosted header.
- Responsive down to phone width; respects reduced-motion settings. No new dependencies, and no API or business-rule
  changes.
- Checked with headless Chrome screenshots (light, dark, and 390 px phone via an iframe, because headless Chrome's minimum
  window is 500 px). Fixed a mobile overflow (flex children needed `min-width: 0`).
**Files:** `frontend/index.html`, `src/styles.css` (rewritten), `src/theme.js`, `src/components/{Icons,Poster,AuthShell}.jsx`
(new), `src/components/{Layout,Status,Filters,ShowtimeChip}.jsx`, `src/pages/*`.
**Run:** as in D04.S1 → http://localhost:5173 (sun/moon button top-right switches the theme)

---

## D05.S1 — Query logging in development; the N+1 problem shown and fixed  ✅ Done
**Date:** 2026-12-19

**What was done**
- Created the `core` app (the plan's home for shared utilities) with `QueryCountMiddleware` (`core/middleware.py`):
  - It counts and times every SQL query of a request with `connection.execute_wrapper()`.
  - It logs `GET /api/showtimes/?city=delhi 200 | 2 queries in 18.1 ms` (logger `core.queries`), and logs a **WARNING**
    with an N+1 hint above 10 queries.
  - It adds an `X-Query-Count` response header.
  - It's installed **only when `DEBUG` is true**, first in `MIDDLEWARE`.
- Added `LOGGING` to settings: `core.queries` at INFO to the terminal, and `django.db.backends` (every SQL statement with
  its duration) at DEBUG only when `LOG_SQL=True`. Added `LOG_SQL=False` to `.env.example`.
- `catalog/tests/test_n_plus_one.py` shows the problem on purpose:
  - Serializing showtimes from `Showtime.objects.all()` costs exactly **1 + 3N** queries: **16 for 5 rows, 31 for 10**.
  - The API's `select_related("movie", "theatre__city")` queryset costs **1** for both.
  - The two return identical data, and the SQL contains 3 `INNER JOIN`s.
- `core/tests/test_middleware.py` (4 tests): the count header, one log line per request, the N+1 warning, and no
  leaking of queries after the request ends.

**The N+1 problem, and why `select_related` fixes it**
- `ShowtimeSerializer` reads `showtime.movie`, `showtime.theatre` and `showtime.theatre.city`. Those are foreign keys:
  the showtime row only holds `movie_id` and `theatre_id`.
- With a plain `Showtime.objects.all()`, Django loads only the showtime columns. The first time each row's `.movie` is
  read, Django runs `SELECT ... FROM catalog_movie WHERE id = %s`. The same happens for `.theatre`, and then for
  `.theatre.city`. That's **1** query for the list **+ 3 per row**. 20 rows per page = 61 queries, and every query is a
  network round trip to PostgreSQL. It grows with the data, which is why it often goes unnoticed with 3 rows on a laptop.
- `select_related("movie", "theatre__city")` tells Django to add `INNER JOIN catalog_movie`, `INNER JOIN catalog_theatre`
  and `INNER JOIN catalog_city` to the **same** query, and to build the related objects from those extra columns. Reading
  `.movie` later costs nothing because the object is already attached.
- `prefetch_related` is the other tool: it runs **one extra query per relation** (`WHERE id IN (...)`) and joins the
  results in Python. Use it for *many*-valued relations (a movie's showtimes, many-to-many). `select_related` only works
  for single-valued ones (ForeignKey, OneToOne).

**Files**
- `backend/core/__init__.py`, `apps.py`, `middleware.py`, `tests/__init__.py`, `tests/test_middleware.py` — created
- `backend/catalog/tests/test_n_plus_one.py` — created
- `backend/config/settings.py` — changed: `core` app, middleware when DEBUG, `LOG_SQL`, `LOGGING`
- `.env.example` — changed: `LOG_SQL`

**How to verify**
```bash
cd backend
../.venv/bin/pytest catalog/tests/test_n_plus_one.py -v -s   # prints 16 / 31 queries vs 1 / 1
../.venv/bin/pytest -q                                       # 112 passed
../.venv/bin/python manage.py runserver                      # then browse the UI; watch the terminal:
#   INFO core.queries: GET /api/showtimes/?movie=2&city=bengaluru 200 | 2 queries in 6.0 ms
LOG_SQL=True ../.venv/bin/python manage.py runserver         # also prints every SQL statement
```
Checked live: cities, showtimes and theatres all logged 2 queries; logged-out `me` logged 0 (no session cookie means
nothing to look up); the `X-Query-Count: 2` header is present; `LOG_SQL=True` printed the `COUNT(*)` and the JOINed SELECT.

**Concepts to study**
- **N+1 queries:** lazy loading of related objects, one query per row. Detect it with query counts; fix it with
  `select_related` (FK/one-to-one → JOIN) or `prefetch_related` (many-valued → one `IN` query per relation).
- **Middleware:** a callable wrapping every request and response. Order matters: the first in the list is outermost.
- **`connection.execute_wrapper()`:** Django's hook around every SQL statement, for counting, timing or blocking queries.
  It works even with `DEBUG=False`, unlike `connection.queries`.
- **QuerySet caching:** a QuerySet stores its rows after the first evaluation. A class-level `queryset = ...` is one
  shared object, so always use `.all()` (or `get_queryset()`) to get a fresh one. This bit the first version of
  today's test, which got 0 queries and another test's rows.

**Decisions and trade-offs**
- `execute_wrapper` instead of reading `connection.queries`: it needs no `DEBUG`, gives exact per-request scope, and also
  times queries.
- Middleware only in `DEBUG`: wrapping every query has a small cost and the logs are noisy, so production would use real
  monitoring (APM, `pg_stat_statements`) instead.
- Warning threshold of 10 queries: our endpoints use 2 (COUNT + SELECT) plus up to 2 for session and user, so >10 almost
  certainly means N+1. Adjust `SUSPICIOUS_QUERY_COUNT` if it gets noisy.
- Only the `default` database connection is counted. That's all this project has.

**Suggestions / follow-ups** (not done)
- Day 13 replaces this plain-text logging with structured JSON logs and a request ID. This middleware can then include
  that ID in its log line.

---

## D05.S2 — Movie and theatre counts on `/api/cities/` (annotate, Q, F)  ✅ Done
**Date:** 2026-12-19

**What was done**
- `CityViewSet.get_queryset()` annotates each city with:
  - `theatre_count = Count("theatres", distinct=True)`
  - `movie_count = Count("theatres__showtimes__movie", distinct=True, filter=Q(upcoming) & Q(not cancelled))`. This is
    the same rule as `/api/movies/?city=`, and a test checks the two agree.
- Added `.order_by("name")`, because Django skips `Meta.ordering` on GROUP BY queries. The first run caught this:
  Mumbai came before Bengaluru, and DRF warned "unordered object_list".
- New `CityWithCountsSerializer` adds `movie_count` and `theatre_count`. The plain `CitySerializer` (nested inside
  theatres) stays as it was.
- Still **2 queries** for the whole list (COUNT + one SELECT ... GROUP BY), and a test checks that.
- `catalog/tests/test_city_counts.py` (9 tests): counts, past/cancelled ignored, matches the movies filter, query
  count, ordering, **distinct inflation shown on purpose** (wrong: 4 and 5, right: 2 and 3), **annotate vs aggregate**,
  **Q** (OR and NOT), **F** (dubbed shows: the showtime's language differs from the movie's).
- UI: each city card shows "12 movies / 6 theatres".

**annotate vs aggregate**
- `annotate()` adds a calculated value **to every row** and you still get a queryset of objects:
  `City.objects.annotate(n=Count("theatres"))` gives each city a `.n`. It becomes `GROUP BY city`.
- `aggregate()` collapses the **whole queryset into one dict**: `City.objects.aggregate(n=Count("theatres"))` gives
  `{"n": 30}`. No GROUP BY; it's the end of the chain.

**Why `distinct=True`**
Two counts across relations make Django JOIN city → theatre → showtime. One city becomes many rows (one per showtime),
so a plain `Count("theatres")` counts **joined rows**, not theatres. `distinct=True` produces `COUNT(DISTINCT ...)`.

**Q and F**
- `Q(...)` is a condition object: combine with `&`, `|`, `~`. Used here as `Count(..., filter=Q(...))`, which turns
  into SQL `COUNT(...) FILTER (WHERE ...)`.
- `F("field")` refers to a column **of the same row** inside SQL, e.g. `exclude(language=F("movie__language"))`. Also
  used for safe in-database updates like `update(seats_left=F("seats_left") - 1)` (Day 8 territory).

**Files**
- `backend/catalog/views.py`, `serializers.py`, `tests/test_api.py` — changed
- `backend/catalog/tests/test_city_counts.py` — created
- `frontend/src/pages/CityPicker.jsx`, `src/styles.css` — city card counts

**How to verify**
```bash
cd backend && ../.venv/bin/pytest -q                # 121 passed
curl -s localhost:8000/api/cities/ | python3 -m json.tool   # movie_count / theatre_count per city
```
Checked live: every seeded city shows 12 movies / 6 theatres (the seed spreads all movies across all cities).

**Decisions and trade-offs**
- Counting in SQL, not in Python (`len(city.theatres.all())`), avoids loading every theatre and showtime.
- A separate serializer instead of making `CitySerializer` read optional attributes: explicit and schema-accurate.
- The double JOIN with DISTINCT is fine at 30 theatres and 1,680 shows. At large scale, two `Subquery` counts avoid the
  row multiplication entirely. Worth knowing, not needed yet.

---

## D05.S3 — `explain_query` command; plans with and without the Day 1 index  ✅ Done
**Date:** 2026-12-19

**What was done**
- `catalog/query_plans.py` (reusable from `manage.py shell`):
  - `showtime_list_queryset(**filters)` builds the exact `/api/showtimes/` query (the viewset queryset +
    `ShowtimeFilter` + `LIMIT 20`).
  - `explain(qs)` runs `EXPLAIN (ANALYZE, BUFFERS)` via Django's `QuerySet.explain()`.
  - `indexes_dropped(names)` drops indexes inside a transaction that is always rolled back.
  - `DAY1_INDEXES` is read from `Showtime.Meta.indexes`.
- `manage.py explain_query` with `--movie/--theatre/--city/--date`, `--without-index`, `--drop-index NAME`
  (repeatable, validated against `pg_indexes`), `--compare`, and `--no-analyze`. With no filter it uses the first
  movie with shows.
- `catalog/tests/test_explain_query.py` (12 tests): the plan is printed, `LIMIT 20`, ANALYZE vs estimates only,
  filters applied, compare, errors (unknown index, bad date, empty DB), and **indexes restored after a run and after
  an exception**.
- Mutation check: removing `set_rollback(True)` failed `test_without_index_drops_them_only_for_the_run`; restored.
- `docs/daily/day-05.md` written, with a "How to read a query plan" section.

**Results (real data)**
- Seed (1,680 shows):
  - With the index: `Index Scan using showtime_movie_start_idx`, 25 rows read, 69 pages, 0.84 ms.
  - Without it: Bitmap scan on the FK `movie_id` index, 140 rows, 23 removed by filter, a sort of 117, 18 pages,
    0.52 ms.
  - At this size the index doesn't help.
- Experiment with ~304,000 shows (inserted inside a rolled-back transaction):
  - With the index: **0.09 ms, 58 pages**.
  - Without it: **12.5 ms, 2,041 pages**.
- Conclusion: the index's cost stays flat as data grows; judge indexes by rows read and sorts, not by ms on tiny data.
- The real dev DB was checked afterwards: all 6 showtime indexes present, 1,680 rows.

**Files**
- `backend/catalog/query_plans.py`, `management/commands/explain_query.py`, `tests/test_explain_query.py` — created
- `docs/daily/day-05.md` — created

**How to verify**
```bash
cd backend
../.venv/bin/python manage.py explain_query --compare
../.venv/bin/python manage.py explain_query --movie 2 --city bengaluru --without-index
../.venv/bin/pytest -q          # 133 passed
```

**Concepts to study**
- Reading plans: scan types, Index Cond vs Filter, join types, cost vs actual, loops, buffers.
- Composite index column order: `(movie_id, start_time)` serves `movie_id = X AND start_time >= Y ORDER BY
  start_time`. The reverse order wouldn't.
- Transactional DDL in PostgreSQL.

**Decisions and trade-offs**
- `BUFFERS` added to `ANALYZE`: pages touched is a steadier measure than milliseconds on a warm laptop.
- Dropping indexes takes a lock on the table until the rollback. That's fine on a dev DB, and documented in the
  helper's docstring.

**Suggestions / follow-ups** (not done)
- The FK index `catalog_showtime_movie_id_b429db24` is **redundant**: the composite `(movie_id, start_time)` index
  starts with `movie_id`, so it can answer anything the single-column one can. The same goes for `theatre_id`.
  Removing them (`db_index=False` on the FKs + migration) saves write cost and disk. **Your call**; I haven't changed it.

---

## Hosting prep — Render + Neon (extra, not a plan step)  ✅ Done (code); deploying needs the developer's accounts
**Date:** 2026-12-20

**What was done**
- Added `gunicorn==27.0.1` (production app server) and `whitenoise==6.12.0` (static files from Django) to
  `requirements.txt`. The developer approved both.
- Settings:
  - `DATABASE_URL` support via `env.db()` with `CONN_MAX_AGE=60` and health checks; the local `DB_*` variables still work.
  - `DJANGO_CSRF_TRUSTED_ORIGINS`; Render's `RENDER_EXTERNAL_HOSTNAME` is added to the allowed hosts and trusted origins
    automatically.
  - `DJANGO_SECURE=True` switches on the proxy SSL header, the HTTPS redirect, secure cookies and HSTS (1 day).
  - WhiteNoise middleware and `STATIC_ROOT`; compressed static storage.
  - `WHITENOISE_ROOT = frontend/dist` (when built), with hashed `/assets/` cached as immutable.
- `core/views.py` `frontend_app` plus a last catch-all URL: page URLs get the React `index.html` (`no-cache`), while
  `api/`, `admin/` and `static/` are excluded.
- `render.yaml` (free web service; Render generates a fresh secret key; `DATABASE_URL` entered in the dashboard),
  `build.sh`, `engines.node` in `package.json`, `backend/staticfiles/` in `.gitignore`, and a pytest filter for
  WhiteNoise's "no staticfiles dir" warning.
- `core/tests/test_frontend_app.py` (11 tests). `docs/deploy.md` has the step-by-step guide.

**Verified**
- 144 tests pass; ruff is clean.
- `check --deploy` with production settings leaves only 2 warnings, both deliberate: HSTS include-subdomains and
  preload, which are wrong for an `onrender.com` subdomain.
- Production dress rehearsal (gunicorn, `DEBUG=False`, built UI, collectstatic):
  - Pages, assets (immutable cache), the admin and its CSS, the API and the API's 404 all behaved correctly.
  - A full CSRF login worked.
  - With `DJANGO_SECURE=True`: HTTP gives a 301 to https; through the proxy header it returns 200 with Secure cookies
    and HSTS.
  - The temporary user was deleted.

**Not done / known gaps**
- The actual deploy: it needs the developer's Render and Neon accounts (see `docs/deploy.md`).
- The React build's JS/CSS isn't pre-compressed (WhiteNoise compresses only collectstatic files). The files are small
  and cached forever.
- Demo data goes stale after 7 days until ingestion (Days 16–19); re-run `seed_data --reset` against Neon.

---

## D06.S1 — One consistent error format  ✅ Done
**Date:** 2026-12-20

**What was done**
- `core/exceptions.py` `api_exception_handler` (set as DRF `EXCEPTION_HANDLER`): every API error is now
  `{"error": {"code", "message", "fields"}}`.
  - It builds on DRF's handler, so the status codes and the `Retry-After` / `WWW-Authenticate` headers are kept.
  - Validation: field errors go into `fields`; errors not tied to a field (`non_field_errors`, or a plain
    `ValidationError("...")`) become the `message`.
  - `code` comes from the DRF exception (`not_authenticated`, `permission_denied`, `not_found`, `method_not_allowed`,
    `throttled`, `parse_error`, ...). Validation errors use `validation_error`.
  - Unexpected crashes: the traceback is logged (`core.exceptions` logger) and the client gets a JSON 500 with **no
    internal details**. With `DEBUG=True` the exception propagates to Django's debug page instead.
- `core/views.py` `not_found` / `server_error` as `handler404` / `handler500`: URLs no view handles (`/api/citys/`)
  and crashes outside DRF answer JSON under `/api/`; other URLs keep Django's normal pages.
- `core/schema.py` postprocessing hook: a shared `Error` component in the OpenAPI schema. Every operation lists 400,
  403, 429 and 500; endpoints that need a login also list 401, and paths with `{id}` also list 404.
- Moved the `api_client` fixture to `backend/conftest.py` so every app's tests can use it.
- Updated 11 existing tests to the new body shape. New `core/tests/test_errors.py` (16 tests): 400 (fields,
  non-field, malformed JSON), 401 (header kept), 403 (CSRF), 404 (object, bad page, unknown API URL, non-API page),
  405, 429 (`Retry-After`), 500 (hidden details + logged traceback; DEBUG re-raises; JSON vs HTML outside DRF), schema.
- Frontend: `ApiError` reads `error.message/code/fields`; `errorsFrom()` shows field errors under inputs, other errors
  at the top of the form.

**Verified**
- 160 tests pass; ruff is clean; the schema validates with `--fail-on-warn`; the frontend builds.
- Mutation check: switching off `EXCEPTION_HANDLER` failed 21 tests. Restored.

**Concepts to study**
- **DRF exception handling:** views raise exceptions (`NotFound`, `ValidationError`, ...); DRF's handler turns them
  into responses. A custom handler can reshape every error in one place.
- **Why stable error codes:** clients branch on `code`, never on the English `message`, which may change or be
  translated.
- **Don't leak internals on 500:** exception text can contain SQL, paths or secrets. Log it, don't return it.
- `handler404`/`handler500` only run with `DEBUG=False`.

**Decisions and trade-offs**
- A nested `"error"` object instead of RFC 7807 `application/problem+json`: simpler for this project and easy to
  extend. RFC 7807 is the standard to look at for public APIs.
- `fields` is always present (possibly `{}`), so clients never need to check that it exists.
- Field errors keep DRF's nesting (a list per field, nested dicts for nested serializers).

---

## D06.S2 — Throttling: anonymous, user, and a stricter login rate  ✅ Done
**Date:** 2026-12-20

**What was done**
- `REST_FRAMEWORK`:
  - `DEFAULT_THROTTLE_CLASSES` = `AnonRateThrottle` (per IP) + `UserRateThrottle` (per user).
  - Rates: anon **120/min**, user **240/min**, login **5/min**. Each can be changed with
    `THROTTLE_ANON_RATE` / `THROTTLE_USER_RATE` / `THROTTLE_LOGIN_RATE`.
  - `NUM_PROXIES` comes from `DJANGO_NUM_PROXIES` (default `None`).
- `LoginView`: `throttle_classes = [AnonRateThrottle, ScopedRateThrottle]` with `throttle_scope = "login"`.
- An explicit `CACHES` setting (`LocMemCache`), with a comment on why that changes on Day 9.
- `backend/conftest.py`: an autouse `clear_cache` fixture, so throttle counters never leak between tests.
- `core/tests/test_throttling.py` (9 tests):
  - per-IP limit; the 429 body and `Retry-After`; separate budgets per IP; the user limit; the login limit, which
    refuses even the right password once used up; the login limit doesn't block browsing;
  - **per-process counters shown** (a second LocMemCache lets a blocked client through);
  - **`X-Forwarded-For` spoofing** dodges the limit without `NUM_PROXIES` and doesn't with it.
- `docs/deploy.md`: rate limits on the server, and how to set `DJANGO_NUM_PROXIES` after the first deploy.

**Verified**
- 169 tests pass; lint and schema are clean.
- Mutation check: changing the login scope to `anon` failed 2 tests. Restored.
- Live on runserver: 5 wrong logins gave 400, the 6th gave **429**
  `{"error": {"code": "throttled", "message": "Request was throttled. Expected available in 60 seconds.", ...}}` with
  `Retry-After: 60`. `/api/cities/` still returned 200.

**Where throttle state is stored, and why that changes on Day 9**
- DRF stores, per client key (e.g. `throttle_anon_127.0.0.1`, `throttle_user_3`, `throttle_login_127.0.0.1`), a
  **list of recent request timestamps** in Django's **cache**. On each request it drops timestamps older than the
  window, counts the rest, and refuses if the count has reached the limit ("sliding window").
- The cache is currently `LocMemCache`: a dictionary **inside one Python process**. That means:
  1. Each gunicorn worker or server instance has its own counters, so the real limit is (number of processes) x
     (configured limit).
  2. A restart or deploy wipes the counters.
- Day 9 makes Redis the cache backend. Every process then reads and writes the **same** counters, so limits are real
  and survive restarts.
- Remaining gap: DRF's read-then-write of the list isn't atomic, so two simultaneous requests can both slip through at
  the edge. That's fine for abuse protection, but not for exact quotas.

**Concepts to study**
- Throttling vs permissions: a permission decides *whether* you may; a throttle decides *how often*.
- Scoped throttles for sensitive endpoints; 429 + `Retry-After`.
- Client IP behind proxies: `X-Forwarded-For` and why to trust only the last N entries.
- `monkeypatch` vs the `settings` fixture: DRF caches the rates on the throttle class at import time.

**Suggestions / follow-ups** (not done)
- Register could get its own scope (e.g. `10/hour`) to slow mass sign-ups.
- Login could also be limited per *username* (catches a slow attack spread across many IPs).
- After deploying, set `DJANGO_NUM_PROXIES` (see `docs/deploy.md`).

---

## D06.S3 — factory_boy factories; tests refactored onto them  ✅ Done
**Date:** 2026-12-20

**What was done**
- Added `factory_boy==3.3.3` to `requirements-dev.txt` (named in the plan).
- `catalog/tests/factories.py`: `CityFactory`, `MovieFactory`, `TheatreFactory` and `ShowtimeFactory`.
  - `Sequence` gives unique ids and names; the slug is derived from the name.
  - `SubFactory` builds the related movie, theatre and city.
  - Showtimes default to **tomorrow 19:45 IST, relative to now**, available, 100 seats, in the movie's language.
- `accounts/tests/factories.py`: `UserFactory` with `factory.django.Password` (always hashed, including overrides;
  checked with a probe test).
- Refactored onto factories:
  - `test_api.py` (71 helper calls) and `test_city_counts.py` (33), converted by a paren-aware script and then tidied.
  - The catalog `conftest.py` fixtures; `test_n_plus_one` (`create_batch`); `test_explain_query`;
    `test_seed_data`; and the account and throttling `user` fixtures.
  - All the old `make_*` helpers and `itertools.count` id counters are deleted.
- **This removed the fixed 20 Dec 2026 19:45 fixture**, which would have become "the past" tonight. The only fixed date
  left is in the `__str__` test, which only formats a time.
- `catalog/tests/test_factories.py` (5 tests): related objects, upcoming by default, uniqueness, `__` overrides,
  `.build()`, hashed passwords.
- `docs/daily/day-06.md` written.

**Verified**
- 174 tests pass; ruff clean; `check` clean; no missing migrations; the schema validates.
- The tests stayed the same apart from data setup. One needed its theatre name stated explicitly, because it had
  relied on the old helper's default.

**Concepts to study**
- Factories vs fixtures: fixtures are named shared objects; factories make any number of objects with only the
  relevant fields spelled out.
- `Sequence`, `LazyAttribute`, `LazyFunction`, `SubFactory`, `__` overrides, `.build()` vs `.create()`,
  `create_batch`.

**Decisions and trade-offs**
- The factories live in `<app>/tests/factories.py` (test-only code, not shipped).
- The catalog `conftest.py` keeps a few *named* fixtures (Bengaluru, Kaveri Nights, Aurora), now built with factories,
  because many readable tests depend on those names.
- `test_setup.py` still calls `User.objects.create_user` directly, because that test is *about* `create_user`.

---

## D07.S1 — Leftovers from days 1–6  ✅ Done
**Date:** 2026-12-20

**Review of open follow-ups**

| Follow-up | Status |
| --- | --- |
| Hide past shows; one error format; 401 for logged-out; city counts; fixed-date fixture | Already resolved (D02.S3, D06.S1, D03.S2, D05.S2, D06.S3) |
| Swagger "Try it out" POSTs and CSRF | **Fixed today** (see below) |
| `psycopg` + `psycopg-binary` on two lines | **Tidied today:** `psycopg[binary]==3.3.10` (dry-run install: nothing changes) |
| Redundant single-column FK indexes on showtime | **Waiting for the developer's decision**; not changed |
| Rotate the secret key and DB password (they're in commit `3cf2b0b`) | The developer chose to keep them for local use; the server gets its own (Render-generated) |
| `total_seats` for the "filling fast" rule | Belongs to Day 11 |
| Swagger assets from a CDN (needs internet) | Would need `drf-spectacular-sidecar`, a new dependency; not done |
| Register throttle, per-username login throttle | Suggestions only; not done |

**Swagger "Try it out" and CSRF: what was really wrong**
- The old note guessed that Swagger couldn't send CSRF at all. Testing showed drf-spectacular *does* add `X-CSRFToken`,
  but with the token **rendered into the page at load time**.
- `login()` rotates the CSRF token, so in Swagger: login → 200, then logout → **403** "CSRF token ... incorrect",
  until a page reload.
- The fix: `SPECTACULAR_SETTINGS["SWAGGER_UI_SETTINGS"]` as a raw JS string (drf-spectacular inserts strings
  unquoted). It overrides `requestInterceptor` with one that reads the **current** `csrftoken` cookie before every
  non-GET request, the same as the React `api.js`.
- Verified:
  - The rendered page's script parses with `node --check`.
  - A cookie-driven login → logout sequence gives 200 → **204** (it was 200 → 403).
  - `config/tests/test_api_docs.py` gained a test for the interceptor.
  - The probe user was deleted.

**Files**
- `backend/config/settings.py` (`SWAGGER_UI_SETTINGS`), `backend/config/tests/test_api_docs.py`,
  `backend/requirements.txt`

**Verified:** 175 tests pass; ruff clean.

---

## D07.S2 — README, architecture doc, coverage report  ✅ Done
**Date:** 2026-12-20

**What was done**
- `README.md`: what the project is, the stack, prerequisites, one-time setup (venv, `.env`, role/database with
  `CREATEDB`, migrate, seed, superuser, npm), how to run both servers, tests/lint/coverage/schema commands, handy
  commands, the API at a glance, and the project layout.
- `docs/architecture.md`:
  - The components (development vs production diagram).
  - **One request traced end to end:** the movie page's `GET /api/showtimes/?movie=2&city=bengaluru`, through React
    routing → `apiGetAll` → Vite proxy → each middleware → URL routing → DRF auth/permission/throttle → `get_queryset`,
    filters, pagination → **the 2 real SQL queries** (captured with `LOG_SQL=True`) → serializer → envelope →
    middleware out (`Vary`, `nosniff`, `X-Query-Count: 2`) → page 2 → React render.
  - A "where to look" table.
- Coverage: added `pytest-cov==7.1.0` to `requirements-dev.txt`. The plan asks for a coverage report; this is a
  dev-only tool. `[tool.coverage.*]` in `pyproject.toml` enables branch coverage and leaves out migrations, tests,
  `manage.py` and `wsgi/asgi`.
- Coverage found one untested path: a view raising **Django's** `PermissionDenied` (not DRF's). Added a test.

**Coverage: 98% (640 statements, 82 branches), 176 tests**
- Every app module is at 100%.
- `config/settings.py` is at 76%. The missed lines are production-only branches (`RENDER_EXTERNAL_HOSTNAME`,
  `DATABASE_URL`, `DJANGO_SECURE`) and the DEBUG-only middleware insert. They're covered by the D06 hosting dress
  rehearsal, not by automated tests.

**Verified**
- Every command and flag in the README exists (`seed_data --reset/--seed`, `explain_query --compare`,
  `spectacular --validate --fail-on-warn`, `pytest --cov-report`), and the doc links resolve.
- Not done: a from-scratch install on a clean machine. The role/database commands mirror the Day 0 setup.
- The `htmlcov/` and `.coverage` outputs are git-ignored, and were deleted after the run.

**Files**
- `README.md`, `docs/architecture.md` — created
- `backend/pyproject.toml` (coverage config), `backend/requirements-dev.txt` (pytest-cov),
  `backend/core/tests/test_errors.py` (Django PermissionDenied test)

**Concepts to study**
- Line vs **branch** coverage: branch coverage also checks that both outcomes of each `if` ran.
- Coverage shows what *ran*, not what was *checked*: a line can be executed by a test that asserts nothing. Mutation
  checks (used throughout days 2–6) test the assertions.

---

## D07.S3 — Day 7 notes and the week-1 quiz  [docs]  ✅ Done
**Date:** 2026-12-20
- `docs/daily/day-07.md`:
  - a summary of today and of week 1, and a concepts-by-day table;
  - the week's common mistakes, and a **10-question week-1 quiz with answers**;
  - the open Own-it tasks for days 1–6, and a pending decision (the redundant FK indexes);
  - suggested commits plus the `week-1` tag commands.

---

## Real cinemas and films, 10–15 shows per theatre (extra, not a plan step)  ✅ Done
**Date:** 2026-12-20
- `seed_data` now uses **real data where possible**:
  - 30 real cinemas, 6 per city, with their real areas, from District listings. Examples: PVR Sathyam (Royapettah),
    PVR Select City Walk (Saket), INOX GVK One (Banjara Hills), PVR ICON Phoenix Palladium (Lower Parel).
  - 11 real films running in Dec 2026, with real languages and release dates. Examples: Avengers: Doomsday, Dune: Part
    Three, King, Ramayana: Part 1, Jailer 2, Vrushakarma, King 100, Athimanoharam.
- **Still made up:** showtimes, prices, formats and seats. The UI label now reads "Simulated shows".
- **Runtime and certificate:** confirmed from news reports for 3 films (Doomsday, Dune 3, King). For the others they
  are estimates, marked `confirmed=False` in `FILMS`.
- **Timetables:**
  - Each theatre runs **10–15 shows a day** on 3–4 screens, about 2,630 shows in total.
  - Each screen plays films back to back (runtime + 25 min turnaround, rounded to 5 min), so shows on a screen never
    overlap.
  - Shows run from 9:00, with the last start by 23:00.
  - Films get shows only from their release date (King, King 100 and Athimanoharam start on 24 Dec).
- **City taste:** the local language and big films get more shows. Only big films get 3D, IMAX or 4DX. Evening shows
  cost ₹40 more, and the metros have a city premium. English films are sometimes dubbed into the local language.
- **No Kannada film:** no December 2026 Kannada release was found, so none was invented.

**Verified**
- 181 tests pass (5 new seed tests), ruff is clean, the schema validates, and the UI builds.
- New tests check that:
  - every theatre-day has 10–15 shows;
  - no show starts before the film's release;
  - shows on one screen never overlap;
  - premium formats are used only for big films;
  - the real names are present.
- The dev database was reseeded: 2,632 shows, per theatre-day min 10 and max 15.

**Files**
- `backend/catalog/management/commands/seed_data.py` (rewritten), `backend/catalog/tests/test_seed_data.py`
- `frontend/src/components/Layout.jsx`, `frontend/src/components/AuthShell.jsx`, `backend/config/settings.py`
  (API description), `README.md`, `docs/deploy.md`

---

## Movie posters and theatre maps (extra, not a plan step)  ✅ Done
**Date:** 2026-12-20
- **Backend** (migration `0002_movie_poster_theatre_location`):
  - `Movie.poster_url` (blank means no poster).
  - `Theatre.latitude`/`longitude`: `FloatField`s with range validators.
  - A `CheckConstraint` requires both coordinates or neither.
  - Exposed in the movie/theatre serializers (coordinates are JSON numbers) and in the movie summary nested in
    showtimes. The theatre admin has an "On map" ✓/✗ column.
- **Posters:**
  - 10 of 11 films have real posters, linked from TMDB (`w342`). Every link was checked to return an image.
  - King 100 only has a 2027 "in production" TMDB entry, so it keeps the generated artwork.
  - `Poster.jsx` draws the generated artwork underneath, so a missing or broken image never looks broken.
  - The movie page has a blurred-poster backdrop.
- **Data fix:** TMDB lists Mr. Bhaarath as Tamil (original title in Tamil script), so it is now Tamil, not Malayalam.
- **Coordinates:**
  - All 30 cinemas were geocoded once with OpenStreetMap Nominatim (rate-limited) and stored in `seed_data.py`, so
    seeding never calls the internet.
  - The bad matches were caught and fixed: Fun Republic matched Coimbatore, Dynamix matched Dahisar, and INOX
    National matched a bank.
  - INOX Prism Mall is street-level only ("Prism road").
- **Maps:** Leaflet and react-leaflet, with OpenStreetMap tiles.
  - CARTO was tried first, but it now needs an API key.
  - Dark theme = a CSS `invert + hue-rotate` filter on the tiles only.
  - City page: an Airbnb-style list and map side by side, stacked on phones. Pill pins, hover synced both ways, and
    popups with "Showtimes" and "Directions".
  - Theatre page: a small map plus a Google Maps "Get directions" button (no API key needed).
  - The map is lazy-loaded into its own chunk (45 kB gzipped), so pages without a map don't download Leaflet.

**Verified**
- 188 tests pass, ruff is clean, the schema validates, there are no missing migrations, and the UI builds.
- New tests cover:
  - the API fields, and that coordinates are numbers or null;
  - the both-or-neither constraint and the range validation;
  - every seeded cinema is within ~35 km of its city's other cinemas (this catches a Coimbatore-type mismatch);
  - posters are present except King 100;
  - the admin "On map" column.
- Screenshots were checked:
  - the Chennai, Delhi and Mumbai maps (light theme);
  - the theatre page map (dark theme);
  - the movie hero;
  - the phone layout.
- Leaflet's CSS loads after ours, so our overrides use two-class selectors (`.theatre-map.leaflet-container`).

**Files**
- Backend: `catalog/models.py`, `catalog/migrations/0002_*.py`, `catalog/serializers.py`, `catalog/admin.py`,
  `catalog/management/commands/seed_data.py`, and tests (`test_api.py`, `test_models.py`, `test_seed_data.py`, new
  `test_admin.py`).
- Frontend: `components/Poster.jsx`, new `components/TheatreMap.jsx`, new `components/LazyTheatreMap.jsx`, new
  `location.js`, `pages/CityMovies.jsx`, `pages/TheatrePage.jsx`, `pages/MovieShowtimes.jsx`, `styles.css`,
  `package.json` (leaflet, react-leaflet).
- Docs: `README.md` (credits), `docs/architecture.md`.

**Concepts to study**
- Map tiles: a map is a grid of 256×256 images addressed by zoom/x/y. Leaflet only fetches the ones on screen.
- Code splitting: `React.lazy(() => import(...))` makes Vite emit a separate file, downloaded on first use.
- CSS specificity and order: when two rules are equally specific, the one loaded last wins.

---

## Week-1 Own-it tasks (days 1–6), done by Claude at the developer's request  ✅ Done
**Date:** 2026-12-21
The plan says Own-it tasks are the developer's to do by hand. On 2026-12-21 the developer asked Claude to do all the
open ones. They are listed here so it's clear these weren't hand-written practice.

- **Day 1: `Showtime.screen_name`** (migration `0003_showtime_screen_name`).
  - A `CharField(max_length=50, blank=True)`, where blank means unknown.
  - Shown in the admin list and searchable there.
  - The seed fills it with "Screen 1"–"Screen 4", and the overlap test now groups by it instead of parsing
    `external_id`.
  - Not in the API yet: add it to `ShowtimeSerializer` when the UI needs it.
- **Day 2: `?language=` on `/api/showtimes/`.**
  - `CharFilter(lookup_expr="iexact")` on the *screening's* language, so `?language=tamil` includes Avengers
    dubbed in Tamil.
  - An unknown language returns an empty list, not a 400, because languages are free text (unlike `?format=`).
- **Day 3: `first_name`.**
  - Optional on register (the model's `blank=True` and `max_length=150` come through `ModelSerializer`), and
    returned by `me`, login and register.
  - UI: an optional "First name" field on the register form. The header and account page greet by first name,
    falling back to the username.
- **Day 4: request map.** See `docs/ui-requests.md`, captured by loading every page and reading the server log
  (the same requests the DevTools Network tab shows). Findings:
  - a 401 on `me` on every logged-out page load (expected);
  - 5 sequential showtime pages on the movie and theatre pages;
  - the whole city list fetched just to show one city's name.
- **Day 5: sold-out shows per theatre for tomorrow.**
  - `catalog.query_plans.sold_out_per_theatre_queryset(day=None)` filters with `.values(...).annotate(Count)`,
    which means GROUP BY theatre.
  - The day is a **range** on `start_time`, not `__date`: `__date` wraps the column in a function, so no
    `start_time` index could be used.
  - New `explain_query --sold-out [--date YYYY-MM-DD] [--compare]`.
  - Plan on the dev database (2,633 shows): **Seq Scan** on showtime (103 pages, ~1 ms), identical with and
    without the Day 1 indexes. Those indexes lead with `movie_id` or `theatre_id`, and this query filters by time
    and status across all theatres.
  - At this size a full scan is the right plan. With tens of thousands of shows, a `(start_time)` index or a
    partial index `WHERE status = 'sold_out'` would start to pay off.
  - The seed currently makes very few sold-out shows tomorrow: 1 (`seats_left == 0` is a 1-in-201 chance).
- **Day 6: `core/permissions.py` `IsStaffOrReadOnly`.**
  - GET, HEAD and OPTIONS are open to all; writes need `is_staff`.
  - Its custom message comes out in our standard error format.
  - Not used by any view yet (Day 18).

**Verified**
- 211 tests pass (+23), ruff is clean, the schema validates (`?language=` now appears in Swagger), there are no
  missing migrations, and the UI builds.
- Mutation check: letting any logged-in user write in `IsStaffOrReadOnly` makes 5 permission tests fail. Restored.

**Files**
- Backend:
  - `catalog/models.py`, `catalog/migrations/0003_showtime_screen_name.py`, `catalog/admin.py`,
    `catalog/filters.py`, `catalog/query_plans.py`, `catalog/management/commands/explain_query.py`,
    `catalog/management/commands/seed_data.py`
  - `accounts/serializers.py`, `core/permissions.py`
  - tests: `catalog/tests/test_api.py`, `test_admin.py`, `test_seed_data.py`, `test_explain_query.py`,
    `accounts/tests/test_auth_api.py`, new `core/tests/test_permissions.py`
- Frontend: `pages/RegisterPage.jsx`, `pages/AccountPage.jsx`, `components/Layout.jsx`
- Docs: new `docs/ui-requests.md`; `docs/daily/day-07.md` (Own-it table: marked done, and corrected `screen_name`
  to belong on `Showtime`)

---

## Fix: map showed "Access blocked" on the live site  ✅ Done
**Date:** 2026-12-21
- **Symptom:** on https://movie-ticket-monitor.onrender.com the map tiles showed OpenStreetMap's "Access blocked:
  app is not following the tile usage policy" picture.
- **Cause:** OpenStreetMap blocks browser tile requests that carry no `Referer`. Django's
  `SECURE_REFERRER_POLICY` default (`same-origin`) stops the browser sending our address to any other site.
- **Fix:** `referrerPolicy="strict-origin-when-cross-origin"` on the Leaflet `TileLayer` only. Tiles now send just
  our origin (no page path), and the rest of the site keeps the strict policy.
- **Verified:**
  - With a browser-like request, no Referer gives the 403 picture (6.7 kB), and our origin as Referer gives the
    real tile (42 kB).
  - All 12 tile `<img>` elements on the city page carry the attribute.
- **Lesson:** headless-Chrome screenshots had shown working tiles, so they missed this. Check the tile responses
  themselves.

---

## D08.S1 — `watchlists` app and the `Subscription` model  ✅ Done
**Date:** 2026-12-21

**What was done**
- New app `watchlists` with `Subscription`.
  - `user` (CASCADE) and a required `city`; optional `movie`, `theatre`, `format`, `date_from`, `date_to`.
  - `event_types` is a PostgreSQL `ArrayField` of the change types; `is_active` and `created_at`.
  - Empty means "any" for every optional field, and `[]` means "all event types".
- `EventType` choices are defined once in `watchlists/models.py`. The Day 10 `alerts` app will reuse them.
- Database rules:
  - A `CheckConstraint` makes `date_to >= date_from`.
  - `city`, `movie` and `theatre` use **PROTECT**.
  - Ordered newest first.
- Admin with a list, filters, search, autocomplete and `list_select_related`.
- **`seed_data --reset` now updates the catalogue in place** with an upsert on `(source, external_id)` and replaces
  only the showtimes. Catalogue ids stay stable, so watchlists stay valid across the weekly demo refresh.
  - A seed row that was dropped from the lists is deleted.
  - If a watchlist still uses that row, the reset stops with a clear error and changes nothing.

**Files**
- `backend/watchlists/` — created: `apps.py`, `models.py`, `admin.py`, `migrations/0001_initial.py`,
  `tests/factories.py`, `tests/test_models.py`
- `backend/config/settings.py` — changed: `watchlists` in `INSTALLED_APPS`
- `backend/catalog/management/commands/seed_data.py` — changed: `upsert()`, `remove_old_rows()`, and `save_*`
  replace `delete_seed_data()` and `create_*`
- `backend/catalog/tests/test_seed_data.py` — changed: 4 tests that reset keeps ids, updates in place, removes
  dropped rows and refuses to delete rows still in use

**How to verify**
- `cd backend && ../.venv/bin/python manage.py sqlmigrate watchlists 0001` shows `"event_types" varchar(30)[]` and
  the `CHECK (... "date_to" >= "date_from")`.
- `../.venv/bin/pytest watchlists catalog/tests/test_seed_data.py -q` passes.
- On the dev database, King and PVR Sathyam keep ids 37 and 109 across `seed_data --reset`.

**Concepts to study**
- `ArrayField`: a list in one PostgreSQL column. It suits a short, fixed set of choices, and you can query it with
  `__contains`. `default=list` gives each row its own empty list.
- `on_delete`: CASCADE for things that belong to a user, PROTECT for shared data that others depend on.
- Upsert (`INSERT ... ON CONFLICT DO UPDATE`), done with `bulk_create(update_conflicts=True, unique_fields=...)`.
  It needs a unique constraint to detect the conflict.
- Defence in depth: the serializer (S2) gives friendly errors, and the `CheckConstraint` guards everything else.

**Decisions and trade-offs**
- A dedicated `EventType` list, rather than waiting for Day 10, because the array needs choices now. Day 10 imports
  it, so there is one source of truth.
- PROTECT, not CASCADE, on the catalogue links. CASCADE would have wiped every user's watchlists on each
  `seed_data --reset`. PROTECT made `--reset` fail, which is why the seed command now upserts.
- Showtimes are still delete-and-recreate. Nothing user-owned points at them yet; Day 10 events will, and
  ingestion (Days 16–19) updates in place.
- Only the FK indexes Django adds automatically. The Day 11 matching query will decide which composite index is
  worth adding.

**Suggestions / follow-ups** (not done)
- After deploying, `seed_data --reset` on Neon will use the new in-place refresh. The first run after this change
  updates rows rather than recreating them; the ids from today's seed stay.

---

## D08.S2 — Watchlist serializer validation  ✅ Done
**Date:** 2026-12-21

**What was done**
- `SubscriptionSerializer`.
  - Input: `city` (required), and optionally `movie`, `theatre`, `format`, `date_from`, `date_to`, `event_types`
    and `is_active`.
  - Output adds `id`, `created_at`, and read-only `city_name`, `movie_title` and `theatre_name`.
- `user` is deliberately not a field, so a client can't create or move a watchlist into someone else's account.
- `event_types`: a `ListField` of `ChoiceField`s. Unknown types become field errors, and duplicates are removed
  with the order kept.
- `validate()` checks two rules, each error under the field to fix:
  - `date_to >= date_from`, reported on `date_to`;
  - the theatre must be in the chosen city, reported on `theatre`.
- **PATCH-safe:** the rules use the saved value (`self.instance`) for any field that wasn't sent.

**Files**
- `backend/watchlists/serializers.py` — created
- `backend/watchlists/tests/test_serializers.py` — created: 17 tests (valid input, field errors, PATCH)

**How to verify**
- `cd backend && ../.venv/bin/pytest watchlists/tests/test_serializers.py -q` gives 17 passed.
- Mutation check: making `value_of()` ignore the saved values makes the 2 PATCH tests fail. Restored.

**Concepts to study**
- `validate_<field>()` checks one field; `validate()` checks rules across fields. A dict passed to
  `ValidationError` puts each message under its field.
- `partial=True` (PATCH): only the sent fields are in `attrs`, so cross-field rules must look at `self.instance`.
- `source="movie.title"` with `allow_null=True` follows a foreign key for output, and gives null when it's empty.

**Decisions and trade-offs**
- The movie isn't required to be showing in the city. "Tell me when Dune arrives in Pune" is the
  `new_movie_in_city` alert.
- IDs as input and names as read-only output, instead of nested objects. Writing stays simple, and reading needs
  no extra requests.
- Dates in the past are allowed: the plan doesn't ask for that rule, and it is easy to add (see below).

**Suggestions / follow-ups** (not done)
- Possibly reject a `date_to` in the past, since that watchlist could never alert.
- The 20-active-watchlists cap is the Day 8 Own-it task, left for the developer.

---

## D08.S3 — `/api/watchlists/` viewset  ✅ Done
**Date:** 2026-12-21

**What was done**
- `SubscriptionViewSet` (`ModelViewSet`) at `/api/watchlists/` and `/api/watchlists/{id}/`, mounted in
  `config/urls.py`.
- `get_queryset()` returns only `request.user`'s watchlists, with `select_related("city", "movie", "theatre")`.
  Another user's id is simply not found, so it gives a 404.
- `perform_create()` saves with `user=request.user`.
- `permission_classes = [IsAuthenticated]` is written out explicitly.
- `http_method_names` has no PUT (405), matching the contract's PATCH.
- The schema summaries are filled in, and there's a `swagger_fake_view` guard for docs generation.

**Files**
- `backend/watchlists/views.py`, `backend/watchlists/urls.py` — created
- `backend/config/urls.py` — changed: mounts `watchlists.urls` under `/api/`

**How to verify**
- Manual run on the dev server with curl, two temporary users (since deleted) and the CSRF token:

  | Step | Result |
  |---|---|
  | Logged out | 401 |
  | Create | 201 (duplicate event type removed) |
  | Owner lists | 1 result |
  | Other user lists | empty |
  | Other user GET, PATCH or DELETE of the owner's watchlist | 404 |
  | Owner pauses it | 200, `is_active=false` |
  | Theatre in another city | 400 on `theatre` |
  | Dates backwards | 400 on `date_to` |
  | PUT | 405 |
  | No CSRF token | 403 |
  | Delete, then GET | 204, then 404 |

- The list ran a fixed 4 queries (session, user, count, page), or 3 when empty.
- `../.venv/bin/python manage.py spectacular --validate --fail-on-warn` is clean.

**Concepts to study**
- **Object-level security through the queryset.** Filtering `get_queryset()` by the user protects list, retrieve,
  update and delete at once, because `get_object()` looks up inside that queryset.
- **404 vs 403 for other people's objects.** A 403 confirms the id exists; a 404 reveals nothing.
- `perform_create()` is the hook for values that come from the request, not from the client's JSON.

**Decisions and trade-offs**
- Kept `GET /api/watchlists/{id}/`, which the contract doesn't list. It's harmless and handy for the UI and tests.
- No filters on the list (e.g. `?is_active=`), because the contract doesn't ask for them.

**Suggestions / follow-ups** (not done)
- The 404 message comes from Django and names the model ("No Subscription matches the given query."). A neutral
  "Not found." for every API 404 would hide internal names.

---

## D08.S4 — Watchlist API tests and Day 8 notes  ✅ Done
**Date:** 2026-12-21

**What was done**
- `watchlists/tests/test_api.py` has 18 tests that drive the real endpoints with `APIClient`.
  - **Another user's watchlist returns 404** for view, edit and delete, and stays unchanged. The 404 is identical
    to the one for an id that doesn't exist.
  - **Invalid data returns field errors** in the standard format, for 8 kinds of bad input: no city, unknown city
    or movie, theatre in another city, dates backwards, not a date, unknown event type, unknown format. Nothing is
    saved.
  - Login: 401 when logged out, and 403 for POST without a CSRF token (with a CSRF-enforcing client).
  - The owner comes from the session, never the body (`"user"` is ignored). The list holds only your own
    watchlists, newest first.
  - Pause and resume with PATCH; PATCH rules use the saved values; PUT gives 405; delete gives 204 then 404.
  - The list runs the same number of queries for 1 watchlist and for 10.
  - The API docs list exactly GET, POST, PATCH and DELETE.
- `docs/daily/day-08.md`: summary, a `POST /api/watchlists/` walkthrough, concepts, common mistakes, and a quiz
  with answers.

**Files**
- `backend/watchlists/tests/test_api.py` — created
- `docs/daily/day-08.md` — created

**How to verify**
- `cd backend && ../.venv/bin/pytest -q` gives **260 passed**. `watchlists` is at 100% coverage (98% overall).
- `../.venv/bin/ruff check . && ../.venv/bin/ruff format --check .` is clean. `makemigrations --check` reports no
  changes. `spectacular --validate --fail-on-warn` is clean.
- `check --deploy` with production settings shows only the 2 known HSTS warnings.
- Mutation checks:
  - dropping the `user=` filter from `get_queryset()` makes 6 tests fail;
  - dropping `select_related()` makes the query-count test fail.
  - Both were restored.

**Concepts to study**
- `get_object()` searches inside `get_queryset()`, which is why one filter protects every detail route.
- Comparing the "someone else's id" response with the "missing id" response proves no information leaks.
- `CaptureQueriesContext` compares query counts for 1 and 10 rows, which catches N+1 without hard-coding a number.

**Decisions and trade-offs**
- The invalid-data cases loop inside one test (with the case name in each assert message) rather than a
  parametrize. `TheatreFactory` needs the database, which isn't available when pytest collects parameters.
- Most tests use `force_login` (a real session, CSRF skipped by the test client). One test enforces CSRF to prove
  the protection is on.

**Suggestions / follow-ups** (not done)
- Own-it: the 20-active-watchlists cap (for the developer).
- Deploy note: Render runs the new `watchlists` migration automatically on the next deploy.

---

## D09.S1 — [UI] My Watchlists page and "Watch this movie"  ✅ Done
**Date:** 2026-12-21

**What was done**
- New page `/watchlists` (login required). It lists your watchlists as cards in plain words, e.g. "King in Chennai ·
  AGS Cinemas · IMAX 2D · 28–30 Dec · Alerts for: Seats available again, Filling fast".
  - Each card has **Pause/Resume** (PATCH `is_active`) and **Delete** (with a confirm). Paused cards are dimmed.
- Create form:
  - city, then movie, theatre (only the chosen city's), format, from and to dates, and event-type checkboxes;
  - the API's field errors appear under the matching input.
- **"Watch this movie"** on the movie page opens `/watchlists?new=1&movie=<id>&city=<slug>` with the form filled in.
  Logged-out visitors are sent to log in and come back to the form.
- A "Watchlists" link in the header; the Account page links to it.
- `api.js`: `apiPatch` and `apiDelete`, sharing one `apiSend()` with `apiPost` (which adds the CSRF header).
- Fixed a React warning on the login and register pages: the poster wall repeats titles, so titles can't be keys.

**Files**
- `frontend/src/pages/WatchlistsPage.jsx` — created
- `frontend/src/api.js`, `format.js` (`EVENT_TYPES`), `main.jsx` (route), `components/Layout.jsx`,
  `components/AuthShell.jsx`, `pages/MovieShowtimes.jsx`, `pages/AccountPage.jsx`, `styles.css` — changed

**How to verify**
- `npm run build` succeeds.
- Driven in headless Chrome against the dev servers, with a temporary user (since deleted):
  - log in;
  - "Watch this movie" on King opens the form with Chennai and King pre-selected;
  - dates backwards shows "The end date can't be before the start date." under "To date";
  - save creates the card, Pause dims it and shows "Resume", Delete removes it;
  - no browser console errors.
- Manually: `npm run dev` plus `runserver`, log in, open a movie, press "Watch this movie".

**Concepts to study**
- Forms that send ids with `null` for "any", and show server-side validation errors per field (`errorsFrom`).
- Dependent selects: the theatre list reloads when the city changes, and the chosen theatre is cleared.
- React list keys must be unique and stable. Use an id, or the position only for a list that never changes.

**Decisions and trade-offs**
- The form lives on the watchlists page and opens via `?new=1`, not a separate route. The movie page's link and the
  "New watchlist" button share one form.
- No edit form for existing watchlists (only pause, resume and delete), as in the plan's step. Editing can reuse
  this form with PATCH later.

**Suggestions / follow-ups** (not done)
- Edit an existing watchlist in the same form.
- A "Watch this theatre" button on the theatre page would work the same way (`?theatre=`).

---

## D09.S2 — Redis as Django's cache (and for throttles)  ✅ Done
**Date:** 2026-12-21

**What was done**
- Redis 8 installed with Homebrew and running as a background service (`brew services start redis`).
- The Python client `redis==8.2.1` was added to `requirements.txt`. It's needed by Django's built-in
  `django.core.cache.backends.redis.RedisCache`. No `django-redis` is needed.
- `settings.CACHES` chooses Redis or local memory:
  - **`REDIS_URL` set:** Redis, with key prefix `mtm`, a 300 s default lifetime and 0.5 s socket timeouts.
  - **Not set, or under pytest:** `LocMemCache`. The Render site keeps working without Redis, and tests can't wipe
    the dev cache.
- **Throttle counters are now in Redis**, because DRF throttles use the default cache. Keys look like
  `mtm:1:throttle_anon_127.0.0.1` and expire after 60 s.
- **`core/cache.py` `ResilientRedisCache`:** if Redis can't be reached, reads return "not cached", writes are
  skipped, and a warning is logged, so the API keeps answering (failure scenario 3).
- The settings comment explains why `LocMemCache` breaks with several processes: separate counters per gunicorn
  worker, invalidation that reaches only one worker, and everything lost on restart.

**Files**
- `backend/core/cache.py` — created
- `backend/core/tests/test_cache.py` — created: Redis down (direct calls and a real API request), LocMem's
  separate counters vs Redis's shared counter, key prefix and TTL
- `backend/config/settings.py` — changed: `REDIS_URL`, `TESTING`, `CACHES`, `core.cache` logger
- `backend/requirements.txt` — `redis==8.2.1`. `.env.example` (and your local `.env`) — `REDIS_URL`

**How to verify**
- `redis-cli ping` returns `PONG`.
- `cd backend && ../.venv/bin/pytest core/tests/test_cache.py -q` gives 5 passed. The two live-Redis tests skip if
  Redis isn't running.
- Live check with `runserver`:
  - 3 requests leave `mtm:1:throttle_anon_127.0.0.1` and `mtm:1:throttle_user_127.0.0.1` in Redis with a 60 s TTL;
  - `brew services stop redis`: requests still return 200, with "Redis unavailable" logged;
  - `brew services start redis`: Redis is used again without restarting Django.
- Mutation check: with Django's plain `RedisCache`, the Redis-down API test returns 500. Restored.

**Concepts to study**
- A cache *backend* is just an object with `get`, `set`, `incr` and so on. `CACHES` picks it, and code using
  `django.core.cache.cache` doesn't change.
- Process memory vs a shared server: why `LocMemCache` is fine for one process and wrong for gunicorn's workers.
- TTL: Redis deletes a key by itself when its time runs out. Throttle keys live as long as their window (60 s).
- Fail open: when a helper service like a cache dies, degrade (slower, no rate limits) rather than go down.

**Decisions and trade-offs**
- Django's built-in Redis backend plus a small subclass, rather than `django-redis`: no extra dependency.
- **Throttles fail open** when Redis is down: requests aren't limited rather than all refused. Availability beats
  strict limits for this app.
- Tests use `LocMemCache`, except the 2 tests that talk to a real Redis on database 15 (away from dev data in 0).
  Those are skipped when Redis isn't running.

**Suggestions / follow-ups** (not done)
- **Production:** the Render site has no Redis yet, so it still uses `LocMemCache` with 2 workers. Render's free
  Key Value (Redis-compatible) service would fix that: create it, then set `REDIS_URL` on the web service. Your
  choice; not done.

---

## D09.S3 — Cache the catalogue lists, with version-key invalidation  ✅ Done
**Date:** 2026-12-21

**What was done**
- `catalog/cache.py`:
  - `CachedListMixin` caches the `list` response data of `/api/cities/`, `/api/movies/`, `/api/theatres/` and
    `/api/showtimes/` for `CATALOG_CACHE_SECONDS` (default 60, from an environment variable);
  - only 200 responses are stored, and an `X-Cache: HIT|MISS` header shows which happened;
  - keys are `catalog:<version>:<host><path>?<sorted query>`, so the order of parameters doesn't matter.
- **Invalidation:** every key contains the catalogue version, and `bump_catalog_version()` (an `INCR`) makes all
  old pages unreachable at once.
  - The version starts from the current time in milliseconds, so it never repeats after Redis is emptied.
  - `catalog/signals.py` bumps on `post_save` and `post_delete` of City, Movie, Theatre and Showtime: immediately,
    and again after the commit.
  - `seed_data` bumps after its commit, because bulk writes skip signals.
- With the cache unavailable (`catalogue_version()` returns None), nothing is cached and requests go to the
  database.
- **Day 8 Own-it, done at the developer's request.** At most **20 active watchlists** per user
  (`SubscriptionSerializer.check_active_limit()`).
  - It's checked only when a watchlist becomes active (create or resume). Paused watchlists and other users'
    don't count.
  - The error is a 400 with a clear message and no field.
- **Day 9 Own-it, done:** inspected the cache keys and TTLs with `redis-cli` (output in `docs/daily/day-09.md`).
- `docs/daily/day-09.md` covers caching trade-offs (staleness, invalidation, memory, complexity), a walkthrough,
  and a quiz. `day-08.md` now marks its Own-it as done.

**Files**
- `backend/catalog/cache.py`, `backend/catalog/signals.py`, `backend/catalog/tests/test_cache.py` — created
- `backend/catalog/apps.py` (connects the signals in `ready()`), `catalog/views.py` (mixin on the 4 list
  viewsets), `catalog/management/commands/seed_data.py` (bump after commit), `config/settings.py`
  (`CATALOG_CACHE_SECONDS`) — changed
- `backend/watchlists/serializers.py`, `watchlists/tests/test_api.py` (6 tests) — the cap
- `docs/daily/day-09.md` — created; `docs/daily/day-08.md` — Own-it marked done

**How to verify**
- `cd backend && ../.venv/bin/pytest -q` gives **288 passed**, 98% coverage.
  - `catalog/cache.py`, `core/cache.py` and `watchlists/serializers.py` are at 100%.
  - ruff, `makemigrations --check` and `spectacular --validate --fail-on-warn` are clean.
  - `check --deploy` shows only the 2 known HSTS warnings, and `npm run build` succeeds.
- Hits: the second identical request to each list endpoint runs **0 queries** (`django_assert_num_queries(0)`).
- Changes: a new, edited or deleted movie, and a new showtime (city counts), are visible on the next request.
  `seed_data --reset` invalidates too.
- Live with Redis:
  - the first request ran 2 queries (MISS), and the same request with the parameters reordered ran 0 (HIT);
  - `movie.save()` in the shell moved `catalog:version` on by 2, and the next request was a MISS.
- Mutation checks:
  - disabling the signal handler fails 4 tests;
  - removing `seed_data`'s bump fails 1;
  - a cap of `>` instead of `>=` fails 2;
  - blocking edits at the cap fails 1.
  - All were restored.

**Concepts to study**
- Version-key invalidation vs deleting keys; coarse vs fine-grained invalidation.
- Django signals (`post_save`, `post_delete`, `AppConfig.ready()`), and why bulk operations skip them.
- `transaction.on_commit()`, and pytest-django's `django_capture_on_commit_callbacks` to run those callbacks in tests.
- What to cache: shared, public, read-heavy data. Never per-user data under a shared key.

**Decisions and trade-offs**
- **One version for the whole catalogue.** Simple and impossible to get subtly wrong, but any change empties every
  cached page. Fine while changes are rare; ingestion (Days 16–19) will bump on every sync, which is still correct.
- **60 s TTL:** a cached showtimes page can list a show that started up to 60 s ago. Accepted; it's configurable.
- **Detail endpoints aren't cached** (the plan asks for lists). They're single-row lookups by primary key.
- **Signals on Showtime** make bulk queryset deletes send one signal per row. `seed_data --reset` went from 0.94 s
  to 1.24 s on 2,633 showtimes. Acceptable for a demo command.
- The watchlist cap isn't race-proof (two requests at 19 at once). It's a soft limit; a lock isn't worth it yet.

**Suggestions / follow-ups** (not done)
- **Production has no Redis yet**, so the Render site caches in each worker's memory.
  - Data changes reach only the worker that made them; the other can serve a page up to 60 s old.
  - Changes made from your machine (e.g. `seed_data` against Neon) reach neither worker; they show within 60 s.
  - Adding Render's free Key Value service and setting `REDIS_URL` fixes this.
  - **Update:** `render.yaml` now describes a free Key Value service linked as `REDIS_URL`, and
    `docs/deploy.md` explains how to apply it (Blueprint sync, or by hand).
- Day 16+ ingestion must call `bump_catalog_version()` after bulk updates (noted in `catalog/cache.py`).

---

## D10.S1 — `alerts` app: `ChangeEvent` and `Notification`  ✅ Done
**Date:** 2026-12-21

**What was done**
- New app `alerts`.
- **`ChangeEvent`:**
  - `type`, using the same `EventType` list as watchlists;
  - links to `city` (required), and optionally `movie`, `theatre` and `showtime`;
  - `old_status` and `new_status` (Showtime statuses, blank when not applicable);
  - a **unique `event_key`**, and `created_at`;
  - `describe()` gives a readable line, e.g. "King · PVR Sathyam, Chennai · Thu 24 Dec, 7:05 pm", in Indian time.
- **`Notification`:** `user`, `subscription`, `event`, `is_read` and `created_at`, newest first by id.
  - **Unique (subscription, event).**
  - Index `(user, id DESC)` for the list.
  - **Partial index** `(user) WHERE NOT is_read` for the unread badge.
- What happens on delete:
  - the showtime link is cleared (`SET_NULL`): `seed_data --reset` replaces showtimes, and alerts must survive;
  - a deleted watchlist's alerts are kept (`SET_NULL`);
  - city, movie and theatre are `PROTECT`;
  - a user's notifications are deleted with the user (`CASCADE`).
- Admin pages for both models: filters, search, `raw_id_fields` for showtimes, users and events.

**Files**
- `backend/alerts/` — created: `apps.py`, `models.py`, `admin.py`, `migrations/0001_initial.py`,
  `tests/factories.py`, `tests/test_models.py` (10 tests)
- `backend/config/settings.py` — `alerts` in `INSTALLED_APPS`

**How to verify**
- `../.venv/bin/python manage.py sqlmigrate alerts 0001` shows:
  - `"event_key" varchar(64) NOT NULL UNIQUE`;
  - `UNIQUE ("subscription_id", "event_id")`;
  - `CREATE INDEX "notification_user_unread" ... WHERE NOT "is_read"`.
- `../.venv/bin/pytest alerts -q` gives 10 passed. The whole suite gives 298 passed.

**Concepts to study**
- Idempotency through unique constraints: a duplicate insert fails (`IntegrityError`), or with
  `bulk_create(ignore_conflicts=True)` is skipped (`ON CONFLICT DO NOTHING`).
- Partial indexes (`Index(condition=...)`): index only the rows a hot query needs.
- Choosing `on_delete` per relation: history (`SET_NULL`), shared data (`PROTECT`), owned data (`CASCADE`).

**Decisions and trade-offs**
- `SET_NULL` on showtime: after `seed_data --reset`, old alerts lose the exact show time, but keep the movie,
  theatre and city. Better than losing the alert, or a reset that refuses to run.
- No denormalised copy of the show time on the event (not in the plan). It can be added if old alerts need it.
- `created_at` uses `default=timezone.now` instead of `auto_now_add`, so services and tests can set the time.
  Day 11 needs "watchlists created before the event".
- Django's automatic single-column FK indexes stay, even where a composite index covers them. Minor extra writes.

---

## D10.S2 — Notification endpoints  ✅ Done
**Date:** 2026-12-21

**What was done**
- `NotificationViewSet` (list plus three `@action`s) at `/api/notifications/`, owner-filtered in `get_queryset()`
  with `select_related` on the event and its city, movie, theatre (and its city) and showtime:
  - `GET /api/notifications/?unread=true|false&after_id=<id>`: newest first, paginated;
  - `GET /api/notifications/unread-count/` → `{"unread": n}`;
  - `POST /api/notifications/{id}/read/` → the notification. Idempotent; someone else's id gives 404;
  - `POST /api/notifications/read-all/` → `{"marked": n}`, as one `UPDATE`.
- `NotificationSerializer`: `id`, `is_read`, `created_at`, `subscription`, a ready-made `message`, and the nested
  `event`:
  - `type` and `type_label`, `old_status` and `new_status`;
  - `city`, `movie`, `theatre` and `showtime` summaries (null when not linked).
- `NotificationFilter`: `unread` is strict `true|false` (made strict in S3), and `after_id` is `id__gt`.
- API docs: summaries and exact response shapes for the actions. `ENUM_NAME_OVERRIDES` gives the shared choice
  lists one name each (`ShowtimeStatusEnum`, `EventTypeEnum`).

**Files**
- `backend/alerts/serializers.py`, `filters.py`, `views.py`, `urls.py` — created
- `backend/config/urls.py` — mounts `alerts.urls`; `backend/config/settings.py` — `ENUM_NAME_OVERRIDES`

**How to verify**
- `spectacular --validate --fail-on-warn` is clean, and shows the 4 notification paths.
- Live with curl, two temporary users and 3 notifications each (since deleted):

  | Step | Result |
  |---|---|
  | Logged out | 401 |
  | `unread-count` | `{"unread":3}` |
  | List | newest first, with `message` and the nested event |
  | Read the same one twice | 200, 200 |
  | `?unread=true` and `?after_id=1` | 2 each |
  | Other user's id, read | 404 |
  | `read-all` | `{"marked":2}`, then `{"unread":0}` |
  | No CSRF token | 403 |

- The list runs a fixed 4 queries (session, user, count, page); `unread-count` runs 3.

**Concepts to study**
- `@action(detail=True|False)`: extra endpoints on a viewset, routed automatically (`url_path` sets the URL).
- Idempotent writes: "mark as read" can be retried safely.
- `queryset.update()`: one SQL `UPDATE`, without loading objects (and without signals).
- `save(update_fields=[...])` writes only the changed column.

**Decisions and trade-offs**
- `unread=false` means "only read" (symmetrical), not "all". To get all, leave the parameter out.
- `read-all` marks everything unread, including alerts that arrived after the user last looked. An `up_to_id`
  parameter could limit that later.
- `message` is built on the server, so every client shows the same text. The structured event is there for
  richer UIs.
- `?type=` is left for the developer: it's today's Own-it.

---

## D10.S3 — Notifications tests and Day 10 notes  ✅ Done
**Date:** 2026-12-21

**What was done**
- `alerts/tests/test_api.py` has 23 tests, every endpoint checked with two users:
  - **Users only see their own notifications:** the list, `unread-count`, `read` (someone else's gives 404,
    unchanged) and `read-all` (marks only your own).
  - 401 on all 4 endpoints when logged out; 403 for a write without CSRF.
  - `read` returns the notification, and is idempotent. `read-all` returns `{"marked": n}`.
  - Filters: `unread` true or false, `after_id`, the two combined, and invalid values give 400 field errors.
  - Response shape, including `new_movie_in_city` with a null theatre and showtime. Alerts survive their showtime
    and watchlist being deleted.
  - The list runs the same number of queries for 1 and 10 notifications. There are no create or delete routes,
    and the API docs list exactly the 4 paths.
- `alerts/tests/test_admin.py`: the list and change pages of both admins load, with search.
- **A bug found by the tests and fixed:**
  - `?unread=maybe` was silently ignored by django-filter's `BooleanFilter`, returning everything;
  - `unread` is now a `ChoiceFilter` (`true|false`), and an invalid value is a 400.
- `docs/daily/day-10.md`: summary, list and read walkthroughs, concepts, common mistakes, and a quiz with answers.

**Files**
- `backend/alerts/tests/test_api.py`, `backend/alerts/tests/test_admin.py` — created
- `backend/alerts/filters.py` — `unread` made strict
- `docs/daily/day-10.md` — created

**How to verify**
- `cd backend && ../.venv/bin/pytest -q` gives **324 passed**. `alerts` is at 100% coverage (98% overall).
- ruff, `makemigrations --check` and `spectacular --validate --fail-on-warn` are clean. `check --deploy` shows only
  the 2 known HSTS warnings. `seed_data --reset` still works.
- Mutation checks:
  - removing the owner filter from `get_queryset()` makes 3 tests fail;
  - joining only `event` (not its relations) makes the query-count test fail;
  - both were restored.

**Concepts to study**
- Ownership tests need two users with data: one user alone can't show a leak.
- Strict vs lenient query parameters: silent fallbacks hide client bugs.

**Decisions and trade-offs**
- Custom actions (`unread_count`, `read_all`) build their own owner-filtered queries without the list filters, so
  `read-all` always means *all* of yours.

**Suggestions / follow-ups** (not done)
- Own-it: `?type=` filter (hints in `day-10.md`).
- Possibly an `up_to_id` on `read-all`, so alerts that arrive while the user reads aren't marked read unseen.

---

## Extra (between D10 and D11) — Ahmedabad and the King 100 poster  ✅ Done
**Date:** 2026-12-21 (developer's request)

**What was done**
- **Ahmedabad** added as the 6th city: Hindi and English shows mostly, a ₹10 premium, and 6 real cinemas with
  OpenStreetMap coordinates:
  - PVR Acropolis (Thaltej) and PVR Palladium Mall (Thaltej);
  - Cinepolis Nexus Ahmedabad One (Vastrapur) and INOX Himalaya Mall (Drive-In Road);
  - PVR Motera, 4D Square Mall (Motera) and PVR Arved Transcube (Ranip).

  Gujarati is the main language, but none of our films are in Gujarati, so nothing is "dubbed" into it.
- **King 100 poster:** it was the only film without one. TMDB now has it (`7EnXsmIxf4vpyPxJudbviZMq3wL`).
  - TMDB lists a March 2027 release, while Indian trade press confirms 24 Dec 2026. We keep 24 Dec, noted in the
    code.
- Seed tests now take their counts from `CITIES`, so adding a city needs no test edits. New tests: every film has a
  TMDB poster; Ahmedabad has its 6 mapped cinemas and showtimes.
- City picker emoji for Ahmedabad (🪁, for Uttarayan). README and deploy docs say 6 cities, 36 cinemas.

**Files**
- `backend/catalog/management/commands/seed_data.py`, `backend/catalog/tests/test_seed_data.py`,
  `backend/catalog/tests/test_cache.py`, `frontend/src/pages/CityPicker.jsx`, `README.md`, `docs/deploy.md`

**How to verify**
- `../.venv/bin/python manage.py seed_data --reset` gives "Seeded 6 cities, 11 movies, 36 theatres and 3154
  showtimes". Existing ids are unchanged, because ids come from slugs.
- `../.venv/bin/pytest -q` gives 325 passed.
- Headless Chrome:
  - the home page lists Ahmedabad (10 movies, 6 theatres);
  - `/cities/ahmedabad` shows 10 posters, a map with 6 markers, and no errors;
  - the King 100 page shows its poster.

**Live site:** after pushing, run `seed_data --reset` against Neon once to add Ahmedabad and the poster there.

---

## Decision — external alerts: Telegram only (demo)
**Date:** 2026-12-21

- **Compared:**
  - **Email** (Brevo or Resend; Render's free plan blocks SMTP, so an HTTPS API would be needed);
  - **WhatsApp via Twilio** (paid per message, Meta-approved templates only, the Sandbox needs rejoining every
    3 days);
  - **Telegram Bot API** (free, our own wording, no phone number stored, no new package).
- **Chosen:** Telegram only, as a demo channel. It's added to `IMPLEMENTATION_PLAN.md` as Day 11b, right after the
  alert logic exists (Day 11).
- Email and WhatsApp aren't planned. The shared `Delivery` table keeps them easy to add later.
- **Agreed rule:** Telegram only delivers existing notifications. Those exist only when a change matches one of
  the user's own active watchlists, so in-app and Telegram always show the same alerts. A per-watchlist
  `telegram` toggle (default on) chooses which watchlists also go to Telegram.
- Full design with the flow, matching rules, tables and delivery rules: `docs/alerts-design.md`.

---

## UI — professional restyle
**Date:** 2026-12-21

- **Goal:** a calmer, product-like look. Removed the playful and "demo" styling.
- **Removed:**
  - the "Simulated shows" header badge;
  - the footer line about simulated shows and learning. The footer is now "© TicketMonitor · Showtimes and
    seat availability across India".
- **Design system (`styles.css`, rewritten):**
  - neutral greys with one rose accent; no gradients, glows, tilt or lift-on-hover effects;
  - smaller radii (6/8/12 px) and subtle shadows;
  - showtimes marked by a coloured left edge instead of tinted cards.
- **Emoji replaced** by SVG icons. New icons: `BellIcon`, `AlertCircleIcon`. `Empty` now takes an icon
  component. The favicon is an SVG ticket.
- **Header nav:** "Cities", and "Watchlists" when signed in.
- **Sign in:** a centred card; the poster-wall art panel is gone.
- **Copy:**
  - neutral wording throughout ("Sign in", "Create account", "Add to watchlist", "Page not found");
  - release dates shown as "24 Dec 2026" (new `formatDate`).
- **Checks:**
  - `npm run build` passes.
  - Headless Chrome screenshots in light and dark: home, city, movie, theatre, sign in, watchlists, account
    and 404. No console errors.
- **Unchanged:** the README still explains that showtimes are simulated, which is useful for developers, and so
  does the API docs description.

---

## D11.S1 — `detect_changes(old, new)`  ✅ Done
**Date:** 2026-12-22

**Plan**
- A pure function in `alerts/services.py`: no database, no clock.
- Input: two small `ShowtimeState` snapshots, before and after. `old` is `None` for a new show.
- Output: `DetectedChange` objects (type, old and new status, `event_key`).

**What was done**
- The status rules:
  - no `old` → `new_showtime` (but a show that starts out cancelled is not news);
  - sold out or cancelled → available or filling fast = `seats_available`;
  - available → filling fast = `filling_fast`;
  - available or filling fast → sold out = `sold_out`;
  - anything → cancelled = `cancelled`;
  - filling fast → available, cancelled → sold out, or a seats-only change = no event.
- **`event_key`** = sha256 of (type, showtime, new status, **10-minute time slot**), 64 hex characters.
- **This differs from the plan's `hash(type, showtime, new_status)`, on purpose.** Without a time part, the same
  change would have the same key forever. A show selling out on Monday and again on Friday could then only alert
  once, ever. Within one slot, a duplicate is still refused. The cooldown (S3) keeps real repeats at least 10
  minutes apart, so they always fall in a new slot.
- `detect_changes` takes `at=` (when the change happened) instead of reading the clock, so it stays pure.

**Files**
- `backend/alerts/services.py` — created
- `backend/alerts/tests/test_detect_changes.py` — 26 tests: every status pair, seats-only, new shows, the key

**How to verify**
- `../.venv/bin/pytest -q alerts/tests/test_detect_changes.py` needs no database and runs in well under a
  second.

---

## D11.S2 — `match_subscriptions(event)`  ✅ Done
**Date:** 2026-12-22

**What was done**
- One query: active watchlists, the event's city, created **at or before** the event.
- Movie, theatre, format and date range: an empty field means "any". The date is the show's date in Indian time.
- `event_types`: empty, or it contains the type (PostgreSQL array `@>`).
- An event with no showtime ("new movie in the city") only matches watchlists with no theatre, format or dates.
  A narrower watchlist hears about the movie through its own `new_showtime` event instead. This is a rule to
  confirm in D12.S1.

**How to verify**
- `test_services.py::TestMatchSubscriptions`: right matches across 7 kinds of watchlist, the created-after rule,
  the date range, and exactly 1 query.

---

## D11.S3 — `record_change(showtime_data)`  ✅ Done
**Date:** 2026-12-22

**What was done**
- Input: a `ShowtimeData` (what a provider says about one show). `ShowtimeData.from_showtime(show, status=…)`
  copies an existing show with some changes.
- Everything runs inside one `transaction.atomic()`:
  1. `select_for_update()` on the showtime, found by (source, external_id), so a second update to the same show
     waits.
     - A new show is created in a savepoint.
     - If two callers create the same show at once, the unique constraint lets one in, and the other locks it
       and carries on as an update.
  2. Save the new state, then `detect_changes(old, new)`.
  3. **Cooldown:** drop a change if the same type was recorded for the same show in the last 10 minutes. The new
     state is still saved.
  4. The first upcoming, not-cancelled show of a movie in a city also adds `new_movie_in_city`, linked to the city
     and movie only.
  5. Each event is saved with `get_or_create(event_key=…)`. An existing key means someone already handled it, so
     it is skipped.
  6. Notifications are created with `bulk_create(ignore_conflicts=True)`.
- Input is checked first: an unknown status or negative seats raises `ValueError`, and nothing is saved.
- Each call is logged: show, created, event key prefixes and the number of notifications.

**How to verify**
- `test_services.py::TestRecordChange` (7 tests):
  - one event and the right notification;
  - the same data twice gives one alert;
  - a flapping show alerts once per kind, and again after the cooldown;
  - a new movie is also announced, but its second show isn't;
  - bad data saves nothing.
- **Mutation check:** 8 rules were broken on purpose, one at a time (cooldown, paused watchlists, created-after,
  format, the first-show check, the key's time slot, cancelled → available, and saving the state). Each one made a
  test fail, and the code was restored afterwards.
  - At first, the cooldown and first-show breaks were *not* caught: the event_key's time slot was hiding them.
  - The tests now put the changes in different time slots on purpose.

---

## D11.S4 — `simulate_change` command  ✅ Done
**Date:** 2026-12-22

**What was done**
- `manage.py simulate_change --type new_showtime|restock|sell_out|cancel --city <slug> [--showtime ID]
  [--movie ID] [--seed N]`.
- It picks a suitable upcoming show (for example, restock picks a sold-out one), builds its new `ShowtimeData`
  and calls `record_change()`. It contains no alert logic.
- New shows get `source="simulated"`, so `seed_data --reset` leaves them alone.
- It prints the show, the events and the number of notifications, or "No alert" (for a cooldown or a non-event).
- Clear errors for an unknown city or showtime, no show to change, and wrong option combinations.

**Files**
- `backend/alerts/management/commands/simulate_change.py`, `backend/alerts/tests/test_simulate_change.py`
  (8 tests)
- `docs/daily/day-11.md`, `docs/alerts-design.md` (status updated)

**How to verify**
- `../.venv/bin/pytest -q` gives **370 passed**; alerts is at 96% coverage.
- ruff and `makemigrations --check` are clean.
- Live on the local database, with a temporary user who had two watchlists: "Chennai, anything" and "King,
  Chennai, sold out only".

  | Command | Result |
  |---|---|
  | `sell_out --city chennai` (Dune) | 1 event, 1 notification (the whole-city watchlist only) |
  | `restock --showtime <same>` | "Seats available again", 1 notification |
  | `sell_out --showtime <same>` | "No alert" (cooldown) |
  | `new_showtime --city chennai` | "New showtime", 1 notification |
  | `sell_out` on a King show | 2 notifications (both watchlists) |
  | `restock --city mumbai` | `No upcoming sold out show in Mumbai to change.` |

  Cleaned up afterwards: the user, the simulated show and the events. The two shows changed were set back to
  available.

**Own it (not done, it's yours):** the "filling fast" rule (for example, under 20% of seats left).

---

## D11b.S1 — Telegram tables  ✅ Done
**Date:** 2026-12-22

**Plan**
- A per-watchlist switch, a one-per-user link table and a per-channel delivery table.
- Secrets only in the environment.

**What was done**
- `Subscription.telegram` (default `True`). The API returns and accepts it.
- `Subscription.summary()` describes a watchlist in words, e.g. "King in Chennai · IMAX 2D · 24 Dec–26 Dec", for
  messages.
- **`TelegramLink`:**
  - `user` (one-to-one) and `chat_id` (bigint);
  - `connect_code` (unique, NULL once used) and `code_expires_at`;
  - `linked_at` and `is_active`.
  - No phone number is stored.
- **`Delivery`:**
  - `notification`, `channel` (`telegram`), `status` (pending, sent, failed or skipped);
  - `attempts`, `created_at`, `sent_at` and `last_error`;
  - **unique (notification, channel)**, and a partial index on pending rows.
- Settings, all read from the environment with empty defaults: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`,
  `TELEGRAM_WEBHOOK_SECRET`, `TELEGRAM_MIN_INTERVAL_SECONDS` (120) and `SITE_URL`.
- Both tables are in the admin. The connect code is hidden there.

**Files**
- `backend/watchlists/models.py`, `serializers.py`, `migrations/0002_subscription_telegram.py`
- `backend/alerts/models.py`, `admin.py`, `migrations/0002_telegram_link_and_delivery.py`
- `backend/config/settings.py`, `.env.example`, `render.yaml`

---

## D11b.S2 — Connect Telegram  ✅ Done
**Date:** 2026-12-22

**What was done**
- `alerts/telegram.py`: a small Bot API client using the standard library `urllib` (**no new dependency**).
  - Errors carry Telegram's reason and code, but never the URL, so the token can't leak into logs.
  - A 403 counts as "blocked".
- `alerts/delivery.py`:
  - `start_linking(user)` makes a one-time 32-character code, valid 15 minutes, and returns
    `https://t.me/<bot>?start=<code>`;
  - `handle_update()` understands `/start <code>` (private chats only), `/stop`, and the bot being blocked
    (`my_chat_member` → kicked);
  - `disconnect(user)`.
- **API:**
  - `GET /api/telegram/` gives `{enabled, linked, linked_at, bot_username}`;
  - `POST /api/telegram/connect/` gives `{url, expires_at}`, or a 503 `telegram_unavailable` without a bot;
  - `POST /api/telegram/disconnect/`;
  - `POST /api/telegram/webhook/` has no login, CSRF or throttle. Instead it requires the
    `X-Telegram-Bot-Api-Secret-Token` header, compared with `hmac.compare_digest`, otherwise 403. It isn't listed
    in the API docs.
- **Commands:**
  - `telegram_webhook --url|--info|--delete` (setWebhook with our secret);
  - `telegram_poll` for local development (getUpdates; no public URL needed);
  - `send_telegram [--loop N]`.

---

## D11b.S3 — Sending, plus the UI  ✅ Done
**Date:** 2026-12-22

**What was done**
- `record_change()` calls `queue_deliveries(event)` inside its transaction.
  - It creates one pending `Delivery` per notification **only if** the watchlist has `telegram` on and the user's
    link is active.
  - No match means no notification, which means no delivery.
- `send_pending_after_commit()` sends with `transaction.on_commit`. Nothing is sent if the transaction rolls back,
  and an error is logged, never raised.
- **`send_pending()`:**
  - one **grouped** message per user;
  - at most one message per user every 120 seconds (the rest wait);
  - each line names the matching watchlist;
  - at most 10 lines, then "…and N more";
  - a "See shows" button only when `SITE_URL` is https;
  - all user text is HTML-escaped.
  - It locks the user's `TelegramLink` row, so two senders can't send the same alerts twice.
  - A failure is retried, then marked `failed` after 5 attempts.
  - A 403 unlinks the user and skips their alerts.
  - A watchlist deleted, or switched off, before sending is skipped.
- **UI** (built freely):
  - an Account page "Telegram alerts" card: connect → "Open Telegram" → the page polls until "Connected", then
    Disconnect;
  - a per-watchlist "Also send to Telegram" checkbox, also in the create form.
- **Bug fixed along the way** (from Day 9): after one Pause, Resume or Telegram click, a watchlist card stayed
  disabled until the page was reloaded. It now becomes clickable again when the refreshed watchlist arrives.

**Files**
- `backend/alerts/delivery.py`, `telegram.py`, `telegram_views.py`, `urls.py`, `services.py`,
  `management/commands/telegram_webhook.py`, `telegram_poll.py`, `send_telegram.py`
- **Tests:** `alerts/tests/conftest.py` (a fake Telegram); `test_telegram_linking.py` (17),
  `test_telegram_delivery.py` (15), `test_telegram_client.py` (14). The root `conftest.py` blocks real Telegram
  calls in every test.
- `frontend/src/components/TelegramCard.jsx`, `pages/AccountPage.jsx`, `pages/WatchlistsPage.jsx`, `styles.css`,
  `Icons.jsx`
- `docs/deploy.md` ("Telegram on Render"), `docs/alerts-design.md`, `docs/daily/day-11b.md`

**How to verify**
- `../.venv/bin/pytest -q` gives **417 passed**.
- ruff, `makemigrations --check` and `spectacular --validate --fail-on-warn` are clean. `npm run build` passes.
- **Mutation check.** 11 rules were broken one at a time, and each made a test fail. The code was restored
  afterwards. The rules:
  - the telegram flag and an active link;
  - codes expiring, and codes being one-time;
  - the interval;
  - 403 handling, and giving up after 5 attempts;
  - group chats ignored;
  - deleted watchlists skipped;
  - the webhook secret.
- **Live**, with a fake bot token and playing Telegram's part with curl:
  - Connect showed the t.me link;
  - the webhook refused the wrong secret (403) and accepted the right one;
  - the Account page switched to "Connected" by itself;
  - `simulate_change` queued a Telegram copy, and Telegram's real answer to the fake token ("Unauthorized") left it
    pending with `attempts=1`. `send_telegram` retried it.
- A real call to api.telegram.org with a fake token returned `401 Unauthorized`, which proves TLS works. The error
  text didn't contain the token.
- Temporary users, events and shows were cleaned up afterwards.

**Not done yet:** a real bot. You create one with @BotFather (5 minutes; `docs/daily/day-11b.md`), then follow
`docs/deploy.md` → "Telegram on Render".

---

## D12.S1 — Edge cases for `alerts/services.py`  ✅ Done
**Date:** 2026-12-22

**Listed, and the developer chose all 9:**
1. a late-night show (12:30 am) belongs to the next *Indian* date;
2. date range edges: both ends included, and open-ended ranges;
3. movie + theatre + format all set must all match;
4. two watchlists for one user give two notifications; a watchlist with several event types matches each;
5. cooldown edges: 9:59 later is still cooling down, exactly 10:00 alerts; it is per type and per showtime;
6. a watchlist created at the event's exact instant matches; one microsecond later doesn't;
7. a replayed `event_key` creates no event and no notifications;
8. new-movie rules: cancelled, past and other-city shows don't count; the event only reaches broad watchlists;
9. two workers creating the same new show at once.

Plus the plan's required test: two workers updating one show at once.

**Decision:** the "new movie in the city" rule from Day 11 stays strict. The alert only reaches watchlists with
no theatre, format or dates. A test now pins this down.

---

## D12.S2 — Edge-case tests  ✅ Done
**Date:** 2026-12-22

**What was done**
- `backend/alerts/tests/test_services_edge_cases.py`: 20 tests for cases 1–8, plus "negative seats are refused".
- `_notify()` docstring corrected: it returns how many watchlists matched, which equals the rows created because
  it only runs for brand-new events.
- **Mutation check.** 12 rules were broken one at a time. Each made a test fail, and the code was restored.
  - The late-night test first **missed** "UTC date instead of Indian date". It was passing the show object as
    built in Indian time, while real code loads it from the database in UTC.
  - The test now reloads the show, and catches it.

---

## D12.S3 — Concurrency tests  ✅ Done
**Date:** 2026-12-22

**What was done**
- `backend/alerts/tests/test_concurrency.py` (`django_db(transaction=True)`):
  - 2 real threads, each with its own PostgreSQL connection, started together with a `threading.Barrier`;
  - `detect_changes` is slowed by 0.3 s, so the race happens every time rather than by luck.
- **Two updates, one show:** one event and one notification.
  - The test also records the `old` status each worker saw: `[available, sold_out]`.
  - That proves the **row lock** made the second worker wait and read the first one's result. The unique
    `event_key` alone would also have given one event, so counting events wouldn't prove the lock.
- **Two creates, one new show:** one showtime, a `new_movie_in_city` and a `new_showtime` event, and 2
  notifications.
  - One worker is `created=True`, the other `False`: it hit the unique index, took the `IntegrityError` path and
    became an update.
- Run 5 times in a row: 5/5 passed. Breaking the lock, or the `IntegrityError` fallback, each makes a test fail.

**How to verify**
- `../.venv/bin/pytest -q` gives **439 passed**.
- `--cov=alerts`: `alerts/services.py` **100%** (target: over 90%).
- ruff and `makemigrations --check` are clean.
- `docs/daily/day-12.md` written, with isolation levels and row locks in PostgreSQL.

**Own it (yours):** write one test completely by hand.

---

## D13.S1 — [UI] Alerts page and unread badge  ✅ Done
**Built:**
- `/alerts`, login required:
  - All / Unread tabs, newest first;
  - unread alerts are highlighted;
  - "Mark as read" per alert (also when following "See shows"), and "Mark all as read";
  - "Load older alerts" (duplicates are skipped);
  - the list reloads when new alerts arrive.
- A bell in the header with an unread badge.
  - `UnreadProvider` polls `unread-count` every 15 s, only while signed in and only while the tab is visible.
  - It's shared with the page, so the badge updates instantly.

**Files:** `frontend/src/unread.jsx`, `pages/AlertsPage.jsx`, `components/Layout.jsx`, `main.jsx`, `format.js`
(`timeAgo`), `api.js` (`toRelative` exported), `Icons.jsx` (`CheckIcon`), `styles.css`.
**Run:** `npm run dev` → http://localhost:5173/alerts.
**Checked in Chrome:**
- with 3 alerts from `simulate_change`, the badge showed 3;
- marking one read took it to 2, and the Unread tab listed 2;
- "Mark all" showed "You're all caught up";
- a new alert created while the page was open appeared within one poll (badge 1, 1 request in 17 s);
- light and dark themes, and no console errors.

---

## D13.S2 — Structured logging with request ids  ✅ Done
**Date:** 2026-12-22

**Plan**
- A request id per request, in a ContextVar, stamped on every log record.
- A JSON formatter, with no new dependency.
- One summary line per request.
- Structured `record_change` fields.

**What was done**
- **`core/logging.py`:**
  - a `ContextVar` request id, `bind_request_id()` and `new_request_id()`;
  - a log-record factory (installed in `CoreConfig.ready()`) that stamps `request_id` on **every** record;
  - `JSONFormatter`: time (UTC), level, logger, message, request_id, any `extra` fields, and the exception
    traceback;
  - `TextFormatter` for local use.
- **`RequestIDMiddleware`**, first in `MIDDLEWARE`:
  - it reuses a valid incoming `X-Request-ID` (8–64 of `A-Za-z0-9._-`) or makes a new 16-character one, so
    nothing can inject fake log lines;
  - it returns the id in the `X-Request-ID` header;
  - it logs one line per request to `core.requests` (method, path, status, duration_ms, and queries in
    development), at INFO, WARNING for 4xx or ERROR for 5xx.
- `QueryCountMiddleware` now hands its count to that line, instead of logging its own. The N+1 warning stays.
- **Settings:**
  - `LOG_FORMAT` is `json` by default in production and `text` with DEBUG;
  - a root logger at INFO. **This fixes a gap:** `alerts.*` INFO lines, including every `record_change`, had no
    handler and were silently dropped;
  - `django` goes through our handler only, so nothing is printed twice.
- **`record_change`** logs `showtime_id`, `new_showtime`, `old_status` and `new_status`, plus `event_ids`,
  `event_types`, `event_keys` and `notifications`, as fields.
- **`simulate_change`** runs under its own `cmd-…` id, and prints `Log id: …`.

**Problems met**
- `extra={"created": …}` crashed. `created` is a built-in LogRecord attribute (the timestamp), so the field is
  now `new_showtime`.
- New events' types printed as `EventType.SOLD_OUT`, so they are now converted to plain `"sold_out"`.

**Files**
- `backend/core/logging.py` (new), `core/middleware.py`, `core/apps.py`, `config/settings.py`,
  `alerts/services.py`, `alerts/management/commands/simulate_change.py`, `.env.example`
- **Tests:** `core/tests/test_logging.py` (21). `core/tests/test_middleware.py` was updated (the query line moved).

**How to verify**
- `curl -H "X-Request-ID: demo-trace-0001" localhost:8000/api/movies/?city=mumbai` returns the same header, and
  the JSON log has `"request_id": "demo-trace-0001"` on its line.
- `simulate_change` printed `Log id: cmd-e7b38de2bc1b4a39`, and the `record_change` JSON line carried that id with
  its event keys.

---

## D13.S3 — `/api/health/`  ✅ Done
**Date:** 2026-12-22

**What was done**
- `core/health.py`, `GET /api/health/`:
  - PostgreSQL `SELECT 1`, and Redis `PING` (only if the cache is Redis, otherwise `"skipped"`), each timed;
  - 200 `{"status": "ok", ...}` or 503 `{"status": "unhealthy", ...}`;
  - only the error *type* in the response, with full details in the logs;
  - `Cache-Control: no-store`, and no authentication, throttle or session queries (exactly 1 query).
- `render.yaml`: `healthCheckPath: /api/health/`. `docs/deploy.md` has a section on health and logs.

**Problems met**
- The live check showed `redis: skipped` while Redis was running. `django.core.cache.cache` is a proxy, so
  `isinstance(..., RedisCache)` was always false. It now uses `caches["default"]`.
- A regression test was added, and bringing the old line back makes it fail.

**How to verify**
- `../.venv/bin/pytest -q` gives **468 passed**. `core/tests/test_health.py` has 8 tests: ok, Redis ok, Redis
  down (503, host name hidden but logged), database down (503), no login or throttle, 1 query, Redis detection.
- ruff, `makemigrations --check`, `spectacular --validate --fail-on-warn` and `npm run build` are clean.
  `check --deploy` shows the same 5 local warnings as before today.
- **Live, against local Redis:** up gives 200 (redis 6 ms); `brew services stop redis` gives **503**
  `ConnectionError`, while `/api/cities/` still answered 200; restarted gives 200. Redis is running again.
- Test data was cleaned up. The 3 changed seed shows were put back to their status before the first event.

**Own it (yours):** follow one `simulate_change` through the logs by its request or event id.

---

## Day 14b — Theatre managers  ✅ Done (D14b.S1–S4)
**Date:** 2026-12-23. Added at the developer's request; the plan was approved with the recommended options.

**Decisions**
- **Delete or cancel:** delete only a show nobody was alerted about. Any other show must be cancelled, so the people
  watching it hear about it.
- **Filling fast:** a button the manager presses. The "Filling fast" alert already existed (available → filling
  fast, since Day 11), so no new alert type was needed.
- **Who becomes a manager:** admin only (Django admin, or the `create_demo_managers` command).

**What was done**
- **S1:**
  - new app `theatre_managers`, with `TheatreManager(user, theatre)` (unique per pair) and migration `0001`;
  - an admin page with autocomplete;
  - `UserSerializer.is_theatre_manager`;
  - `create_demo_managers` and `--remove`. The password is read from `DEMO_MANAGER_PASSWORD` in `.env`, never printed,
    and checked by Django's password validators. It won't take over a normal user who has the same name.
- **S2:**
  - `services.py`: `add_show`, `change_status`, `edit_show` and `delete_show`. Every change calls `record_change()`;
    changes run under a row lock, and other theatres' shows are 404.
  - Rules: shows that started and cancelled shows are locked (409 `show_locked`); a new show must be in the future and
    at most 30 days ahead; no overlapping shows on one screen (cancelled shows don't count); sold out sets seats to 0;
    reopening needs at least 1 seat; delete is refused once anyone was alerted (409 `already_alerted`).
  - Endpoints: `/api/manage/theatres|movies|showtimes/` and `showtimes/{id}/status/`. Every change returns
    `{"showtime", "alerts": {"events", "notifications"}}`.
  - A `manage` throttle (60/min) applies to writes only.
- **S3:** `ManagePage.jsx`:
  - theatre tabs and date chips;
  - a row per show with the buttons that fit its status: Filling fast, Available, Sold out, Reopen (asks for seats),
    Edit, Cancel show (confirmation), and Delete (only while nobody was alerted);
  - an Add show form, with screen suggestions;
  - a green message after each change, e.g. `"Sold out": 1 alert sent`.
  - Also: a "Manage" link in the header for managers, and CSS.

**Problems met**
- The screen list repeated every screen once per show. `.distinct()` with the model's default ordering
  (`start_time`) adds that column to `SELECT DISTINCT`. Fixed with `.order_by()`; a test fails if it comes back.
- The API docs generator crashed on the request-dependent querysets. Fixed with `swagger_fake_view` checks, and the
  serializer now copes without a request.
- The Day 13 health test changed throttle rates through `settings`, which DRF ignores after import, so it proved
  nothing. Both throttle tests now patch `SimpleRateThrottle.THROTTLE_RATES`. The health test now includes a control
  request that does get throttled.

**Demo accounts** (local and Neon; one shared password, in `.env` as `DEMO_MANAGER_PASSWORD`):

| Username | Name | Theatres |
|---|---|---|
| mumbai.manager | Rohan | PVR Dynamix; PVR ICON Phoenix Palladium |
| delhi.manager | Priya | PVR Select City Walk |
| bengaluru.manager | Arjun | INOX Garuda Mall |
| chennai.manager | Kavya | PVR Sathyam |
| ahmedabad.manager | Neha | PVR Acropolis; PVR Palladium Mall |

**How to verify**
- `../.venv/bin/pytest -q` gives **513 passed**. `theatre_managers` has 45 tests and 98% coverage.
  ruff, `makemigrations --check`, `spectacular --validate --fail-on-warn` and `npm run build` are clean.
- **Chrome check:**
  - as `mumbai.manager`: Filling fast, Sold out, Reopen with 15 seats, Cancel and Add show each said "1 alert sent";
  - adding a second show in the same screen slot showed "Screen 9 is busy then…";
  - Edit price showed "This change doesn't send alerts";
  - then, as a user with a Mumbai watchlist: the badge was 5, and `/alerts` listed all five types; `/manage` showed
    "For theatre managers", and the API returned 403;
  - no console errors after the fix.
- **Neon:** `migrate` applied `theatre_managers.0001` and `create_demo_managers` linked 7 theatres; the login was
  checked. The live site kept answering 200. The `/manage` page goes live with the next push.

**Follow-up (developer's request): manager accounts only see the Manage page**
- **Header:** managers see only **Manage**, with no Cities or Watchlists links, no alerts bell, and their name with a
  "Manager" tag that isn't a link. The logo goes to `/manage`.
- **Other pages:** any other page (`/`, cities, theatres, `/watchlists`, `/alerts`, `/account`) sends a manager to
  `/manage`, in `Layout.jsx`.
- **No polling:** the unread-count poll is skipped for managers (`unread.jsx`).
- **Server side:** the watchlists API refuses manager accounts with 403 "Theatre manager accounts can't have
  watchlists." (`watchlists/views.py`, `IsNotTheatreManager`).
- **Checks:** 514 tests pass and the build is clean.
  - In Chrome, a manager visiting 6 different pages always ended on `/manage`, with 0 unread polls.
  - A normal user still saw Cities, Watchlists and the bell, and `/manage` told them "For theatre managers".

**Follow-up (developer's request): no delete, and a more polished Manage page**
- **Delete removed everywhere.** No `delete_show`, no `can_delete` field, no Delete button; `DELETE` on a show answers
  405. A show that shouldn't happen is cancelled, which tells the people watching it.
- **Manage page redesign:**
  - a theatre header card;
  - status tiles with counts (All, Available, Filling fast, Sold out, Cancelled) that also filter the list;
  - each show as one row: time and screen, poster, title, format, language and price, seats left (amber when 20 or
    fewer), alerts sent, a status switch (Available, Filling fast, Sold out), and Edit and Cancel icon buttons;
  - from Sold out, the switch asks how many seats go back on sale;
  - cancelling asks to confirm in a red panel;
  - the Add show form has a poster preview;
  - a toast after each change, e.g. `"Sold out" alert sent to 1 person`;
  - a phone layout.
- `ManagerMovieSerializer` also returns `poster_url`.
- **Checks:** 513 tests pass (two delete tests replaced by one "DELETE gives 405" test), and the schema and
  build are clean.
  - In Chrome: no delete button anywhere; Filling fast, Sold out, Reopen (20 seats) and Cancel each showed the right
    toast; the Cancelled filter showed 1 row.
  - The watching user received all 4 alerts.
  - On a 390 px screen, the page is no wider than the screen, and dark mode was checked.

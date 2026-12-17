# Progress
**Current day:** 1   **Last completed step:** D01.S4   **Next step:** D02.S1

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

# Progress
**Current day:** 0   **Last completed step:** D00.S2   **Next step:** D01.S1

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

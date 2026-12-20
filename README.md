# Movie Ticket Monitoring

Browse movies and showtimes across Indian cities. Coming in weeks 2–3: save watchlists, and get alerted live when
new shows appear or seats open up again.

**All data is synthetic.** No real ticketing service is used.

| | |
| --- | --- |
| Backend | Python 3.13, Django 5.2, Django REST Framework, django-filter, drf-spectacular, PostgreSQL 17 |
| Frontend | React 19, React Router, Vite |
| Tests and tools | pytest, pytest-django, factory_boy, pytest-cov, ruff |
| Coming later | Redis, Celery, FastAPI (synthetic provider), Django Channels, Docker Compose |

How it fits together: [`docs/architecture.md`](docs/architecture.md). Day-by-day notes: [`docs/daily/`](docs/daily/).
Hosting: [`docs/deploy.md`](docs/deploy.md).

## Prerequisites (macOS)

```bash
brew install python@3.13 postgresql@17 node
brew services start postgresql@17      # also starts it at login; `brew services stop postgresql@17` to stop
```

Node must be 22.12 or newer (Vite 8).

## One-time setup

```bash
git clone https://github.com/Deep1345/movie-ticket-monitor.git
cd movie-ticket-monitor

# 1. Python environment
python3.13 -m venv .venv
.venv/bin/pip install -r backend/requirements-dev.txt

# 2. Settings: copy the example and fill in a secret key and a database password
cp .env.example .env
.venv/bin/python -c "import secrets; print(secrets.token_urlsafe(50))"   # paste as DJANGO_SECRET_KEY

# 3. Database user and database (use the same password as DB_PASSWORD in .env)
psql postgres -c "CREATE ROLE movie_user LOGIN PASSWORD 'your_database_password' CREATEDB;"
psql postgres -c "CREATE DATABASE movie_monitor OWNER movie_user;"
#    CREATEDB lets the tests create their own throwaway database.

# 4. Tables, demo data, an admin account
cd backend
../.venv/bin/python manage.py migrate
../.venv/bin/python manage.py seed_data          # 5 cities, 12 movies, 30 theatres, 1,680 showtimes
../.venv/bin/python manage.py createsuperuser

# 5. Frontend packages
cd ../frontend && npm install
```

## Run it

Two terminals:

```bash
# Terminal 1: API on http://localhost:8000
cd backend && ../.venv/bin/python manage.py runserver

# Terminal 2: UI on http://localhost:5173 (forwards /api to :8000)
cd frontend && npm run dev
```

| URL | What |
| --- | --- |
| http://localhost:5173 | The app (sun/moon button switches the theme) |
| http://localhost:8000/api/docs/ | Swagger UI: every endpoint, try them out |
| http://localhost:8000/admin/ | Django admin |

Showtimes cover today plus 6 days, and past shows are hidden. After a week, refresh them with
`../.venv/bin/python manage.py seed_data --reset`. Only seed data is replaced; users stay.

## Tests, lint, coverage

```bash
cd backend
../.venv/bin/pytest                                   # all tests (needs PostgreSQL running)
../.venv/bin/pytest --cov --cov-report=term-missing   # with a coverage report (add --cov-report=html)
../.venv/bin/ruff check . && ../.venv/bin/ruff format --check .
../.venv/bin/python manage.py spectacular --validate --fail-on-warn --file /dev/null   # API schema
cd ../frontend && npm run build                       # the UI compiles
```

## Handy commands

```bash
cd backend
../.venv/bin/python manage.py explain_query --compare             # PostgreSQL's plan, with/without indexes
LOG_SQL=True ../.venv/bin/python manage.py runserver              # print every SQL statement
../.venv/bin/python manage.py seed_data --reset --seed 7          # a different (repeatable) data set
```

In development, every request logs its query count (`INFO core.queries: GET /api/cities/ 200 | 2 queries in 5 ms`)
and returns it in an `X-Query-Count` header.

## API at a glance

All errors look like `{"error": {"code": "...", "message": "...", "fields": {...}}}`. Lists are paginated
(`count`, `next`, `previous`, `results`).

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/api/cities/` | With `movie_count` and `theatre_count` |
| GET | `/api/movies/?city=&language=&search=` | `city` = has upcoming, non-cancelled shows there |
| GET | `/api/movies/{id}/` | |
| GET | `/api/theatres/?city=` · `/api/theatres/{id}/` | |
| GET | `/api/showtimes/?city=&movie=&theatre=&date=&format=` | Upcoming only, earliest first |
| GET | `/api/auth/csrf/` | Sets the `csrftoken` cookie |
| POST | `/api/auth/register/` · `login/` · `logout/` | Need the `X-CSRFToken` header. Login: 5 tries/minute |
| GET | `/api/auth/me/` | 401 when logged out |

## Project layout

```
backend/
  config/      settings (all from environment variables), root URLs
  catalog/     cities, movies, theatres, showtimes + seed_data, explain_query
  accounts/    custom User, session auth, register/login/logout/me
  core/        error format, OpenAPI error docs, dev query counter, serves the built UI
frontend/      React app (src/pages, src/components, src/api.js)
docs/          architecture.md, deploy.md, daily/ notes
IMPLEMENTATION_PLAN.md   the day-by-day plan
PROGRESS.md              what was done, step by step
render.yaml, build.sh    free hosting on Render + Neon
```

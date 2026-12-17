# Day 0 — Inspecting and fixing the project setup

## 1. Summary

This morning the Django project sat at the repo root, had one app called `cinema` that rendered an HTML page,
and had `.env` (with real secrets) committed to git. Now the project lives in `backend/` with an API-only layout:
an empty `catalog` app ready for Day 1, and only the admin is served. Every setting that differs between machines
(debug flag, hosts, database name, user, password, host and port) comes from environment variables in `.env`, which
git now ignores. `pytest`, `pytest-django` and `ruff` are installed and configured, and two smoke tests prove the test
runner can create a PostgreSQL test database.

## 2. Request walkthrough

There is no API yet, so here is the one request the backend serves: `GET /admin/login/` (also what the smoke test calls).

1. **Entry point.** `manage.py runserver` (or the test `client`) sets `DJANGO_SETTINGS_MODULE=config.settings` and loads
   `backend/config/settings.py`. That file reads `../.env` with `django-environ` before anything else runs.
2. **Middleware (going in).** The request passes through `MIDDLEWARE` top to bottom. `SessionMiddleware` loads the session
   from the cookie (if any), `CsrfViewMiddleware` prepares the CSRF token, and `AuthenticationMiddleware` attaches `request.user`
   (here `AnonymousUser`).
3. **URL resolution.** `ROOT_URLCONF = "config.urls"`, so `backend/config/urls.py` is used. `path("admin/", admin.site.urls)`
   matches, and the admin's own URLconf maps `login/` to `admin.site.login`.
4. **View.** The admin login view builds a form and renders `admin/login.html`. That template is found because `APP_DIRS=True`
   makes Django search each installed app's `templates/` folder, including `django.contrib.admin`'s.
5. **Database.** Rendering the login form for an anonymous user does not query PostgreSQL. (Submitting it would query
   `auth_user`, then write to `django_session`.)
6. **Response.** Middleware runs again bottom to top. The CSRF middleware sets the `csrftoken` cookie, and an HTML 200 response is returned.

The other smoke test, `test_database_is_postgresql`, uses `@pytest.mark.django_db`. pytest-django creates
`test_movie_monitor`, runs all migrations into it, and then the test checks `connection.vendor == "postgresql"`.

## 3. Key concepts

- **Settings from the environment (12-factor config).** `env("DB_PASSWORD")` has no default, so if the variable is missing
  Django refuses to start, which is good for secrets. `env.bool("DJANGO_DEBUG", default=False)` has a safe default. On Day 15,
  Docker sets these variables directly, and the same code works unchanged.
- **`BASE_DIR` vs `REPO_ROOT`.** `BASE_DIR` is `backend/` (computed from `settings.py`'s own path, two parents up).
  `.env` lives one level higher so Docker Compose can share it.
- **Git's index.** `.gitignore` only stops *untracked* files from being added. A committed file stays tracked until
  `git rm --cached` removes it from the index. And removing it now does not erase it from old commits: anyone with the history can read it.
- **The test database.** Tests never touch `movie_monitor`. pytest-django creates `test_movie_monitor`, which is why `movie_user`
  needed the `CREATEDB` privilege, and each test runs inside a transaction that is rolled back.
- **Apps.** A Django app is a Python package listed in `INSTALLED_APPS` via its `AppConfig` (`catalog.apps.CatalogConfig`).
  Renaming an app with no migrations is free. Once migrations exist, the app label is baked into table names (`catalog_movie`)
  and migration history, so renaming becomes real work.

## 4. Common mistakes

1. **Adding `.env` to `.gitignore` and assuming the secret is safe.** It is still tracked, and still in history. You need `git rm --cached`,
   and ideally you rotate the secret.
2. **`DEBUG = env.bool("DEBUG", default=True)`.** If the variable is missing in production, debug pages leak settings and stack traces.
   Default to `False`.
3. **Pointing tests at a role that cannot create databases.** The error ("permission denied to create database") shows up at test setup,
   not in your code, which is confusing the first time you see it.

## 5. Quiz

1. Why does `DJANGO_SECRET_KEY` have no default, while `DJANGO_DEBUG` defaults to `False`?
2. After `git rm --cached .env`, does the file still exist on your disk? Is the secret gone from GitHub?
3. Which database do the tests write to, and what happens to it after the test run?
4. With `TIME_ZONE = "Asia/Kolkata"` and `USE_TZ = True`, in which time zone is a showtime stored in PostgreSQL?
5. Why was renaming `cinema` to `catalog` easy today but harder after Day 1?

## 6. Own-it review

No "Own it" task on Day 0.

---

## Answers

1. A missing secret key must stop the app (there is no safe value to guess). A missing debug flag has a safe value, `False`.
2. Yes, it is still on disk: `--cached` only removes it from git's index. No, it is not gone from GitHub: it remains in commit `3cf2b0b`, and only rotating the secret makes the leaked value useless.
3. `test_movie_monitor`. pytest-django creates it at the start, rolls back each test's transaction, and drops it at the end.
4. UTC. `TIME_ZONE` only affects how datetimes are shown and how naive input is interpreted.
5. After Day 1 the app has migrations and tables named `catalog_*`. Renaming would mean changing the app label, table names
   and the `django_migrations` records.

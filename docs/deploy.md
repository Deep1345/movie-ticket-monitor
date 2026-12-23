# Hosting on Render (app) + Neon (database), free tiers

One public address serves everything: the React UI, `/api/`, `/admin/` and `/api/docs/`.

```
browser ──https──> Render (gunicorn + Django + WhiteNoise) ──TLS──> Neon (PostgreSQL)
                    ├─ /api/...      the API
                    ├─ /admin/...    Django admin
                    ├─ /static/...   admin CSS/JS (collectstatic)
                    └─ everything else → the built React app (frontend/dist/index.html)
```

**Free-tier behaviour to expect.** These limits are from late 2026; check the providers' pricing pages.

- **Render:** the app **sleeps after 15 minutes** without visits, and the first visit afterwards takes about a minute.
- **Neon:** the database pauses after 5 minutes idle and wakes in about a second.
- **Fine for a demo:** open the link a minute before you show it.

## What is in the repo for this

| File | Purpose |
| --- | --- |
| `render.yaml` | Describes the Render service: free plan, build and start commands, environment variables. Render **generates a new `DJANGO_SECRET_KEY`** itself, so the local key is never used on the server. |
| `build.sh` | Runs on every deploy: `pip install`, `npm ci && npm run build`, `collectstatic`, `migrate`. |
| `backend/config/settings.py` | `DATABASE_URL` (Neon); Render's hostname auto-allowed; `DJANGO_SECURE=True` switches on HTTPS redirect, secure cookies and HSTS; WhiteNoise serves static files and the React build. |
| `backend/core/views.py` | `frontend_app`: returns the React `index.html` for page URLs like `/cities/mumbai`. |

## One-time setup (about 15 minutes)

### 1. Neon: create the database
1. Sign up at neon.com (free plan) and create a project, e.g. `movie-ticket-monitor`. Pick a region close to the
   Render region you'll choose (e.g. Singapore for India, if both offer it).
2. On the project dashboard, click **Connect**. Switch **off** "Connection pooling", and copy the connection string.
   It looks like `postgresql://user:password@ep-xxxx.region.aws.neon.tech/neondb?sslmode=require`.
   - Why not pooling: Neon's pooler uses PgBouncer in "transaction mode", which doesn't fit Django's persistent
     connections. The direct connection is right for one small app.
3. Treat that string like a password: don't commit it or paste it into chats.

### 2. Render: create the service from the blueprint
1. Push the branch to GitHub (already done for `day-00-setup`). Render deploys one branch; using `main` is usual, so
   merge your work into `main` first, or pick `day-00-setup` in step 4.
2. Sign up at render.com and connect your GitHub account. Give it access to the `movie-ticket-monitor` repo, which
   is fine even though it's private.
3. **New → Blueprint**, then select the repo. Render reads `render.yaml`.
4. It asks for `DATABASE_URL`: paste the Neon string from step 1. Choose the branch, then **Apply**.
5. Watch the deploy log: Python packages → React build → collectstatic → migrate → "Your service is live".
6. Open `https://<service-name>.onrender.com`.

### 3. Load data and an admin account
Render's free plan has no shell, so run these **from your laptop against Neon**. `DATABASE_URL` in the environment
takes priority over the `DB_*` values in `.env`:

The Neon CLI is linked to project `little-morning-41244450` (`neon init`, 2026-12-21). It saved the Neon settings in
**`.env.neon`** at the repo root. That file is git-ignored and is **not** `.env`, so local development keeps using
local PostgreSQL. To run a few commands against Neon, load it in a subshell (the brackets), so it can't leak into
your other commands:

```bash
cd backend
(
  set -a; source ../.env.neon; set +a              # DATABASE_URL now points at Neon, inside the brackets only
  ../.venv/bin/python manage.py migrate            # only needed before the first Render deploy has run
  ../.venv/bin/python manage.py seed_data          # 6 cities, 36 real cinemas, 11 films, ~3,200 shows
  ../.venv/bin/python manage.py createsuperuser    # for https://<service>.onrender.com/admin/
)
```

Without the CLI, `export DATABASE_URL='...'` with the string from the Neon console works the same (then
`unset DATABASE_URL`). To refresh `.env.neon` later, run `neon env pull` and move the new lines out of `.env` again.

## Keeping it working

- **Showtimes run out after a week.** The seed creates shows for today plus 6 days, and past shows are hidden. Until
  the Day 16–19 ingestion keeps data fresh, refresh the demo with
  `(set -a; source ../.env.neon; set +a; ../.venv/bin/python manage.py seed_data --reset)` from `backend/`.
  `--reset` deletes only seed catalogue rows (`source="seed"`); user accounts stay.
- **Redeploys** happen automatically on every push to the chosen branch. Migrations run during the build.
- **Logs:** Render dashboard → the service → Logs.

## Rate limits on the server (added on Day 6)

- **Counters are per worker:** the counters live in each gunicorn worker's memory (`LocMemCache`). With 2 workers, a
  client effectively gets about twice each limit, and a redeploy resets the counters. Day 9's Redis cache fixes this.
- **Client IP is not yet trustworthy:** behind Render's proxy, the client IP comes from `X-Forwarded-For`. Until
  `DJANGO_NUM_PROXIES` is set, a client can put a fake address in that header and dodge the per-IP limits; a test
  shows this.
- **How to set it:**
  1. After the first deploy, check how many addresses Render's proxies add (log `request.META["HTTP_X_FORWARDED_FOR"]`
     for one of your own requests).
  2. Set `DJANGO_NUM_PROXIES` to that number in the Render dashboard.
  - It's not preset, because a wrong value makes everyone share one IP, or trusts a faked one.

## Redis on Render (added on Day 9)

The app uses Redis for its cache and rate-limit counters when `REDIS_URL` is set (see `CACHES` in
`config/settings.py`). Without it, each gunicorn worker keeps its own in-memory cache: limits are counted per
worker, and a change can take up to 60 s to show.

`render.yaml` describes a free **Key Value** service (`movie-ticket-monitor-cache`) and links its address to the
web service as `REDIS_URL`.

- **The site was created as a Blueprint:** in the dashboard open **Blueprints**, then your blueprint. If it doesn't
  sync by itself, click **Manual Sync** and review the changes: one new Key Value service and one new env var.
  Apply.
- **The site was created by hand:**
  1. **New → Key Value**, name `movie-ticket-monitor-cache`, plan **Free**, the **same region** as the web service.
  2. On its page, copy the **Internal Key Value URL** (`redis://red-…:6379`). Don't paste it anywhere public.
  3. Web service → **Environment** → add `REDIS_URL` = that URL → **Save** (it redeploys).

Check it works:

```console
curl -sI https://movie-ticket-monitor.onrender.com/api/cities/ | grep -i x-cache   # x-cache: MISS
curl -sI https://movie-ticket-monitor.onrender.com/api/cities/ | grep -i x-cache   # x-cache: HIT
```

The second request is HIT whichever worker answers it, because both share Redis. If Redis is ever down, the site
keeps working without a cache and logs "Redis unavailable" (`core/cache.py`).

## Telegram on Render (added on Day 11b)

Optional. Without it the site works the same, and the Account page says Telegram isn't available.

1. **Create the bot** in Telegram with @BotFather (steps in `docs/daily/day-11b.md`). You get a token
   like `123456789:AA…` and a username like `TicketMonitorAlertsBot`.
2. **Render → the web service → Environment.** Add the variables below, then **Save, rebuild and deploy**.

   | Key | Value |
   |---|---|
   | `TELEGRAM_BOT_TOKEN` | the token from @BotFather (secret) |
   | `TELEGRAM_BOT_USERNAME` | the bot's username, without `@` |
   | `TELEGRAM_WEBHOOK_SECRET` | a long random string (secret): `python -c "import secrets; print(secrets.token_urlsafe(32))"` |
   | `SITE_URL` | `https://movie-ticket-monitor.onrender.com` |

3. **Tell Telegram where to send updates**, once. Run this from your laptop, with the same token and secret loaded
   in a subshell so they don't stay in your terminal:

   ```bash
   cd backend
   (export TELEGRAM_BOT_TOKEN='<token>' TELEGRAM_WEBHOOK_SECRET='<same secret as on Render>'; \
    ../.venv/bin/python manage.py telegram_webhook \
      --url https://movie-ticket-monitor.onrender.com/api/telegram/webhook/)
   ../.venv/bin/python manage.py telegram_webhook --info   # with the token loaded the same way
   ```

4. **Try it.** Log in on the live site → Account → **Connect Telegram** → **Open Telegram** → press **Start**. The
   card switches to "Connected".

**Free-plan limits:**
- Render's free service sleeps after 15 minutes. Telegram retries webhook calls for a while, so pressing Start on
  a sleeping site still works, just slowly.
- There is no background worker yet (Celery comes on Day 19). An alert is sent to Telegram as soon as it's
  created. Alerts held back by the "one message every 2 minutes" rule wait until that user's next alert, or until
  someone runs `manage.py send_telegram`.

## Health check and logs (added on Day 13)

- **`/api/health/`** answers 200 when PostgreSQL (and Redis, if configured) respond, else 503. `render.yaml` uses
  it as Render's `healthCheckPath`. Render won't switch traffic to a deploy that can't reach the database.
  - Without Redis on Render, the check shows `"redis": {"status": "skipped"}`, which is fine.
  - If you created the service by hand (not from the blueprint), set it yourself: Render → the service →
    Settings → Health Check Path → `/api/health/`.
- **Logs are JSON in production**, one object per line, each with a `request_id`. Every response carries the same
  id in its `X-Request-ID` header.
  - To follow one request: copy the header from the browser (DevTools → Network → the request → Response
    headers), then search the Render logs for it.

## Demo theatre managers (added on Day 14b)

The `/manage` page is for theatre managers. To create the demo accounts on Neon, run this from your laptop. It reads
`DEMO_MANAGER_PASSWORD` from `.env`:

```bash
cd backend
(set -a; source ../.env.neon; set +a; export DATABASE_URL="$DATABASE_URL_UNPOOLED"; \
 ../.venv/bin/python manage.py create_demo_managers)
```

Run it again to reset the password. Add `--remove` to delete the accounts.

## Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| `DisallowedHost` / 400 Bad Request | You added a custom domain: add it to `DJANGO_ALLOWED_HOSTS` and `https://…` to `DJANGO_CSRF_TRUSTED_ORIGINS`. |
| Login says "CSRF Failed: Origin checking failed" | Same as above, for a custom domain. |
| Build fails at `npm ci` | `package-lock.json` is out of date: run `npm install` locally and commit the lock file. |
| Build fails at `migrate` | `DATABASE_URL` is missing or wrong in Render → Environment. |
| Python version error | Set `PYTHON_VERSION` in `render.yaml` to a full version Render supports, e.g. `3.13.x`. |
| Site very slow on first visit | The free instance was asleep. That's normal. |

## Later (Day 15+)

Celery workers and websockets don't fit free PaaS tiers well (Redis itself does, see above). Once Docker Compose exists, move to one VPS (Oracle
Cloud "Always Free" or a small paid VPS) running `docker compose up` behind Caddy for HTTPS.

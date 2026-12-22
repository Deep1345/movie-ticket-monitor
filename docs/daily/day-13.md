# Day 13: Alerts UI and observability basics

## 1. Summary

**Users can now see their alerts.** The header has a bell with an unread count, updated every 15 seconds, and
`/alerts` lists them newest first, with unread ones highlighted and buttons to mark them read.

**The backend can now be seen inside:**
- every request gets an id;
- every log line written while handling it carries that id, as one line of JSON in production;
- `record_change` logs its event keys as searchable fields.

**`/api/health/`** tells Render and uptime monitors whether PostgreSQL and Redis are answering: 200 if so,
503 if not.

## 2. Request walkthrough: `GET /api/health/` with Redis down

1. **`RequestIDMiddleware`** (first in `MIDDLEWARE`, `core/middleware.py`):
   - there's no valid `X-Request-ID` header, so `new_request_id()` gives `6b3e411c5dcd437b`;
   - `bind_request_id()` puts it in the ContextVar;
   - from now on, the log-record factory (`core/logging.py`, installed in `CoreConfig.ready()`) stamps it on
     every record created in this request.
2. **`QueryCountMiddleware`** (development only) starts counting SQL queries.
3. **Session, CSRF and auth middleware** run, but `HealthView` has `authentication_classes = []`, so no session or
   user is loaded.
4. **`HealthView.get()`** (`core/health.py`) runs two checks through `run_check()`:
   - **database:** `SELECT 1` on PostgreSQL works, so `{"status": "ok", "ms": 12.6}`;
   - **redis:** `redis_client()` finds `caches["default"]` is a `RedisCache`, and gets its redis-py client.
     `PING` raises `ConnectionError`. `run_check` logs
     `WARNING core.health "Health check redis failed: Error 61 connecting to localhost:6379…"` (with the
     request id) and returns `{"status": "error", "error": "ConnectionError"}`.
5. **Response** `503 {"status": "unhealthy", "checks": {...}}` with `Cache-Control: no-store`. Only the error
   *type* goes out; the host name stays in the logs.
6. **Back in `QueryCountMiddleware`:** it sets `request.query_count = 1`.
7. **Back in `RequestIDMiddleware`:** it logs
   `{"level": "ERROR", "logger": "core.requests", "message": "GET /api/health/ 503 in 14.2 ms (1 queries)",
   "request_id": "6b3e411c5dcd437b", "status": 503, ...}` (ERROR because it's a 5xx). Then it adds
   `X-Request-ID: 6b3e411c5dcd437b` to the response and resets the ContextVar.

Search the logs for `6b3e411c5dcd437b` and you get both lines: *what* failed, and *which request* it was.

## 3. Key concepts

- **Observability.** Being able to answer "what is the system doing, and why?" from the outside. Its three
  classic signals are logs (today), metrics and traces. Today's request id is the first step towards tracing.
- **Structured logging.** One JSON object per line, with fields like `request_id`, `status`, `event_keys` and
  `duration_ms`. Log tools can then filter (`status >= 500`, `request_id = …`) instead of grepping prose. The
  `message` stays human-readable; `extra={...}` adds the fields.
- **Correlation (request) ids.** One id per unit of work, on every log line it causes, returned to the client in
  a header.
  - A user's bug report can include it.
  - A proxy can pass one in (`X-Request-ID`), so one id follows the request across systems.
  - We only accept safe ids. A malicious header could otherwise inject fake log lines.
- **`ContextVar`.** A variable with a separate value per thread and per async task. Two requests handled at
  the same moment each see their own id, with no locking and no passing it through every function.
- **Log-record factory vs filter.** A handler *filter* only touches records reaching that handler. The *factory*
  runs when any record is created, so every logger (and pytest's `caplog`) sees `request_id`.
- **Log levels as signals.** INFO for normal requests, WARNING for 4xx (the client's problem, worth watching for
  spikes), ERROR for 5xx (our bug). Alerting tools usually page on ERROR.
- **Health checks.**
  - *Liveness* asks "is the process running?" *Readiness* asks "can it do its job?"
  - Ours is readiness: it checks the dependencies.
  - Keep it cheap: one `SELECT 1`, no session, no throttle.
  - It must never 500: any failure becomes a clean 503.
- **Polling.** The badge asks the server every 15 seconds. That's simple and robust, but it costs one request per
  open tab every 15 s, which is why hidden tabs skip it. Day 20 replaces this with a server push (WebSocket).

## 4. Common mistakes

1. **Logging with f-strings and no fields.** `logger.info(f"saved {key}")` builds the text even when the level is
   off, and leaves nothing searchable. Use `logger.info("saved %s", key, extra={"event_key": key})`. Avoid
   `extra` keys that clash with built-in LogRecord attributes (`created`, `message`, `name`…): Python raises
   `KeyError`, which happened to us today.
2. **Trusting `isinstance` on a proxy.** `django.core.cache.cache` *forwards* to the real backend but isn't it. Our
   first health check always said "Redis skipped". Use `caches["default"]` to get the real object, and always
   check a health endpoint against a dependency that is really down.
3. **Leaking internals from public endpoints.** Error messages carry host names, ports, sometimes credentials in
   URLs. Return a short type or code; put the details in the logs, where the request id links them.

## 5. Quiz

1. Why does `RequestIDMiddleware` go *first* in `MIDDLEWARE`?
2. A colleague adds `logger.info("done", extra={"created": True})`. What happens, and how do you fix it?
3. The site keeps working when Redis is down (Day 9). Why should `/api/health/` still return 503 then? And what
   could be a reason *not* to make Render's health check depend on Redis?
4. Two requests are handled at the same time in two threads. Why doesn't one request's id end up on the other's
   log lines?
5. Why does the badge skip polling when the tab is hidden, and refresh as soon as it's visible again?

## 6. Own-it review

Today's Own-it: follow one `simulate_change` through the logs by its request or event id. For example:

```bash
cd backend
LOG_FORMAT=json ../.venv/bin/python manage.py simulate_change --type sell_out --city mumbai 2> /tmp/sim.log
grep "<the Log id it printed>" /tmp/sim.log
```

Ask for a review when you've done it.

---

## Answers

1. Middleware wraps the ones after it. First means it runs before everything else and finishes after. So every log
   line from the other middleware, the view and the services happens *inside* its `bind_request_id()`, and its
   summary line sees the final status, time and query count.
2. Python raises `KeyError: "Attempt to overwrite 'created' in LogRecord"`, because `created` is the record's own
   timestamp. Rename the field (we use `new_showtime`).
3. A degraded dependency should be visible: throttling and caching quietly stop working, and nobody would notice
   without a check. The reason not to: Render's health check decides whether traffic reaches the service. If the
   site works without Redis, a Redis outage could make Render pull a perfectly usable site. Some teams split
   checks: a strict one for monitoring, and a "database only" one for the load balancer.
4. The id lives in a `ContextVar`, and each thread has its own context. `bind_request_id()` sets it only for the
   current request's context and resets it afterwards. The record factory reads the current context's value when
   each record is created.
5. A forgotten background tab would otherwise poll forever, 240 requests an hour per tab, for nobody. When the
   user comes back, the `visibilitychange` event refreshes straight away, so the number is never stale while
   they're looking.

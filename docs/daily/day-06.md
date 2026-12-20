# Day 6 — API quality: errors, throttling and factories

## 1. Summary

This morning, each kind of API error had its own shape: `{"detail": "..."}`, `{"field": [...]}`,
`{"non_field_errors": [...]}`, or an HTML page for crashes. There were no request limits, and test data was built by
hand-written helpers copied between files.

Now:
- **Errors:** every API error is `{"error": {"code", "message", "fields"}}`, documented in the OpenAPI schema. Crashes
  return a safe JSON 500 and log the traceback.
- **Throttling:** anonymous clients are limited per IP, logged-in users per account, and login has a strict 5/minute
  limit.
- **Factories:** all test data comes from factory_boy factories. That also removed the fixed 20 Dec 2026 showtime,
  which would have broken tests tonight.

There are 30 new tests (174 in total).

Before Day 6, the project was also prepared for free hosting on Render + Neon (an extra, not a plan step). See
`docs/deploy.md`.

## 2. Request walkthrough

**The 6th login attempt within a minute.** The request is `POST /api/auth/login/` with a wrong password, from IP
203.0.113.9, through Render's proxy.

1. **Middleware (in).**
   - `SecurityMiddleware` sees `X-Forwarded-Proto: https`, so the request counts as secure (no redirect).
   - `WhiteNoiseMiddleware` ignores it, because it isn't a static file.
   - The session middleware finds no session.
2. **URL.** `config/urls.py` → `accounts.urls` → `LoginView`. (The catch-all `frontend_app` route is never reached: it
   excludes `api/`.)
3. **DRF `initial()`.** Authentication finds no user, so the request is anonymous. `AllowAny` passes.
4. **Throttles** (`LoginView.throttle_classes`), before any view code runs:
   - `AnonRateThrottle`: the key is `throttle_anon_<ip>`. The IP comes from `X-Forwarded-For` when `NUM_PROXIES` is
     set, otherwise from `REMOTE_ADDR`.
     - It reads the list of request times from the **cache**, drops those older than 60 s, and finds fewer than 120:
       OK.
   - `ScopedRateThrottle` with scope `login`: the key is `throttle_login_<ip>`, and the list already holds 5 times
     within 60 s, so the limit of 5 is reached.
     - It raises `Throttled(wait=<seconds until the oldest entry expires>)`.
5. **Exception handling.** DRF calls `core.exceptions.api_exception_handler`:
   - DRF's own handler builds a 429 response with the `Retry-After` header.
   - Our handler replaces the body with
     `{"error": {"code": "throttled", "message": "Request was throttled. Expected available in 42 seconds.", "fields": {}}}`.
6. **What did *not* happen:** the CSRF check and the password check in `LoginView.post()` never ran. Throttles run
   first, so a correct guess can't get through either. No database queries were made.
7. **Middleware (out).** The query counter logs `0 queries` (development only). The response goes back.
8. **UI.** `apiPost` throws `ApiError(429)` with `.message` set to the server's sentence. The login form shows it at
   the top, because `fields` is empty.

## 3. Key concepts

- **A custom exception handler.** DRF converts exceptions raised in views into responses through one function
  (`EXCEPTION_HANDLER`). Wrapping DRF's default keeps the status codes and headers, and lets you reshape every body in
  one place.
- **Stable error codes.** Clients branch on `code` (`not_authenticated`, `throttled`, ...), never on the English
  `message`.
- **Don't leak on 500.** Exception text can contain SQL, file paths or secrets. Log it on the server; return a
  generic message.
- **`handler404` / `handler500`.** Django's pages for URLs no view handles and for crashes outside DRF. They only
  apply with `DEBUG=False`.
- **Throttling.** It limits *how often*, where permissions decide *whether*.
  - Anonymous clients are keyed by IP, users by id, and scoped throttles give one endpoint a stricter limit.
  - The answer is 429 with `Retry-After`.
- **Where throttle state lives.** In Django's cache: right now `LocMemCache`, a dictionary inside one process. So
  each gunicorn worker counts separately, and restarts reset the counts. Day 9's Redis cache is shared by all
  processes.
- **`X-Forwarded-For`.** Behind a proxy, the client IP comes from this header, which clients can also write into.
  Trust only the last `NUM_PROXIES` entries.
- **factory_boy.**
  - `Sequence` gives unique values, `LazyAttribute` derives one field from others, `LazyFunction` computes a value per
    object, and `SubFactory` creates related objects.
  - `factory(field__subfield=...)` reaches into related objects. `.build()` makes an unsaved object;
    `.create_batch(n)` makes many.

## 4. Common mistakes

1. **Overriding throttle rates with the `settings` fixture.** DRF copies the rates onto `SimpleRateThrottle` at
   import time, so the override silently does nothing. Monkeypatch `SimpleRateThrottle.THROTTLE_RATES` instead.
2. **Forgetting to clear the cache between tests.** Throttle counters from one test leak into the next, and tests fail
   depending on their order. `backend/conftest.py` clears it automatically.
3. **Setting `NUM_PROXIES` wrong.** Too low, and clients can fake their IP. Too high, and DRF picks an address that
   isn't the client's, so everyone might share one limit. Measure the real header after deploying.
4. **Fixed dates in factories.** `start_time=datetime(2026, 12, 20, ...)` works until that day passes. Use dates
   relative to now (`tomorrow_at(19, 45)`).
5. **Creating users with `User.objects.create(password="x")`.** That stores plain text. `factory.django.Password` (and
   `create_user`) store a hash.

## 5. Quiz

1. A client sends `POST /api/auth/login/` with malformed JSON (`{not json`). What status and `code` does it get?
2. Why does the 500 response say "Something went wrong on our side" instead of the exception message?
3. With 2 gunicorn workers and `LocMemCache`, roughly how many login attempts per minute can one IP make? Why?
4. Why does the login throttle refuse even the *correct* password after 5 attempts?
5. What does `ShowtimeFactory(theatre__city__name="Pune")` create, and what is the city's slug?

## 6. Own-it review

Today's Own-it task: add a custom permission class `IsStaffOrReadOnly`, with tests. It isn't used yet; it's for
Day 18. Hints:
- Subclass `rest_framework.permissions.BasePermission` and implement `has_permission(request, view)`.
- `SAFE_METHODS` are GET, HEAD and OPTIONS.
- Test it with a tiny `APIView`, as `core/tests/test_errors.py` does. Use `UserFactory(is_staff=True)` for a staff
  user.

Ask for a review when done.

---

## Answers

1. **400**, with `code` `parse_error`. The JSON parser fails before the serializer runs. (With CSRF enforced, a
   logged-out browser request would get 403 for a missing token first.)
2. Exception messages can contain internal details (SQL, file paths, even secrets). The traceback is logged on the
   server (`core.exceptions` logger), and the client only needs to know it wasn't their fault.
3. About **10**: each worker has its own counter in its own memory, so each allows 5. The load balancer spreads
   requests across workers. A shared cache (Redis, Day 9) makes it exactly 5.
4. Throttles run in DRF's `initial()`, before the view's `post()`, so the password is never checked. Otherwise an
   attacker could keep guessing and simply ignore the 429s for wrong guesses.
5. A showtime, plus its own movie and theatre. The theatre's city is created with name "Pune", and `slug` is
   `LazyAttribute(slugify(name))`, so the slug is `pune`.

---

Suggested commits for today (hosting prep, then Day 6):

```
Prepare free hosting on Render + Neon

- gunicorn + whitenoise; DATABASE_URL support; DJANGO_SECURE production switches
- Django serves the built React app (one origin for UI and API)
- render.yaml blueprint (Render generates the secret key), build.sh, docs/deploy.md
```

```
Day 6: consistent error format, throttling, factory_boy factories

- core.exceptions: {"error": {code, message, fields}} for every API error; JSON 404/500 under /api/
- Error responses documented in the OpenAPI schema
- Anon/user throttles and a 5/min login limit; LocMemCache noted (Redis on Day 9)
- factory_boy factories for catalogue models and users; tests refactored onto them
- UI reads the new error format
```

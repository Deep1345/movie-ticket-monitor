# Day 3 — Auth API, sessions and CSRF

## 1. Summary

This morning anyone could call any endpoint, and the project used Django's built-in user model. Now there is an
`accounts` app with our own `User` model and five auth endpoints (`csrf`, `register`, `login`, `logout`, `me`),
built on Django sessions. The API is **private by default**: only views that say `AllowAny` (the catalogue) are
public. Logged-out requests get **401** and forbidden ones **403**. Every state-changing request, including login
and register, must carry a valid CSRF token. 34 new tests prove it, all with CSRF checks switched on.

## 2. Request walkthrough

**`POST /api/auth/login/`** with body `{"username": "asha", "password": "..."}`, header `X-CSRFToken: <token>`,
and cookie `csrftoken=<token>`.

1. **Middleware (in).** `SessionMiddleware` looks for a `sessionid` cookie (none yet), and
   `AuthenticationMiddleware` sets `request.user = AnonymousUser`. `CsrfViewMiddleware` does **not** check this
   request, because DRF's `APIView.as_view()` marks every API view `csrf_exempt` (DRF decides about CSRF itself).
2. **URL.** `backend/config/urls.py` → `include("accounts.urls")` → `auth/login/` → `LoginView` in
   `backend/accounts/views.py`.
3. **Authentication.** DRF runs `SessionAuthenticationWith401.authenticate()` (`backend/accounts/authentication.py`).
   There's no logged-in user, so it returns `None` and skips its CSRF check. The request stays anonymous.
4. **Permission.** `LoginView.permission_classes = [AllowAny]`, so the request passes.
5. **`LoginView.post()`:**
   - `check_csrf(request)` runs DRF's `enforce_csrf()`: it compares the `X-CSRFToken` header with the `csrftoken`
     cookie. If they're missing or don't match, it raises `PermissionDenied` → **403** `{"detail": "CSRF Failed: ..."}`.
   - `LoginSerializer.is_valid()` (`backend/accounts/serializers.py`) checks both fields are present, then calls
     `authenticate()`, which loads the user and compares the password hash. Bad credentials → **400**
     `{"non_field_errors": ["Invalid username or password."]}`.
   - `login(request, user)` cycles to a **new session key**, stores `_auth_user_id` in the session, and rotates the
     CSRF token.
6. **Database.** `SELECT` from `accounts_user` (authenticate), `UPDATE accounts_user SET last_login`, and an
   `INSERT` into `django_session` (the new session row) when the response is sent.
7. **Middleware (out).** `SessionMiddleware` sends `Set-Cookie: sessionid=...; HttpOnly`, and the CSRF middleware
   sends the new `csrftoken` cookie.
8. **Response.** 200 with `UserSerializer(user).data` = `{"id", "username", "email"}`.

On the **next** request (`GET /api/auth/me/`), the browser sends `sessionid`. `SessionMiddleware` loads the row,
`SessionAuthenticationWith401` returns that user, `IsAuthenticated` passes, and `MeView` returns the user.

### curl cookie-jar walkthrough

`curl -c jar` saves cookies into the file `jar`, and `-b jar` sends them back, just like a browser. Run the server
with `../.venv/bin/python manage.py runserver`, then in another terminal:

```bash
B=http://localhost:8000

# 1. Logged out: 401, with the WWW-Authenticate header
curl -i -b jar -c jar $B/api/auth/me/

# 2. Get the CSRF cookie, and read its value out of the jar
curl -b jar -c jar $B/api/auth/csrf/
TOKEN=$(awk '/csrftoken/ {print $7}' jar)

# 3. A POST without the header is refused: {"detail":"CSRF Failed: CSRF token missing."}
curl -b jar -c jar -H 'Content-Type: application/json' \
     -d '{"username":"curl-demo","password":"kaveri-nights-2026"}' $B/api/auth/register/

# 4. With the header: 201, and you're now logged in
curl -b jar -c jar -H "X-CSRFToken: $TOKEN" -H 'Content-Type: application/json' \
     -d '{"username":"curl-demo","email":"demo@example.com","password":"kaveri-nights-2026"}' \
     $B/api/auth/register/

# 5. Who am I? 200 {"id":..,"username":"curl-demo",..}
curl -b jar -c jar $B/api/auth/me/

# 6. Log out (204). Login rotated the CSRF token, so read it again first
TOKEN=$(awk '/csrftoken/ {print $7}' jar)
curl -i -b jar -c jar -X POST -H "X-CSRFToken: $TOKEN" $B/api/auth/logout/

# 7. Log in again (200)
TOKEN=$(awk '/csrftoken/ {print $7}' jar)
curl -b jar -c jar -H "X-CSRFToken: $TOKEN" -H 'Content-Type: application/json' \
     -d '{"username":"curl-demo","password":"kaveri-nights-2026"}' $B/api/auth/login/
```

Open `jar` in an editor: `csrftoken` is a normal line, but `sessionid` starts with `#HttpOnly_localhost`. That
prefix marks it **HttpOnly**: browsers never let JavaScript read it, so a script injected into a page can't steal
the session. `csrftoken` is *not* HttpOnly on purpose, because the UI's JavaScript has to read it to copy it into
the header. (Delete the demo user in the admin when you're done.)

This exact sequence was run against the dev server while writing this note: 401 → CSRF cookie → 403 → 201 → 200 →
204 → 401 → 200.

## 3. Key concepts

- **Custom user model.** `AUTH_USER_MODEL = "accounts.User"`, set before any table points at users. Refer to it
  with `settings.AUTH_USER_MODEL` (ForeignKeys) or `get_user_model()` (code).
- **Sessions.** The server stores session data (here, the user id) in `django_session`. The browser holds only a
  random key in the `sessionid` cookie. Logging out deletes the row, so the key becomes worthless.
- **Authentication vs permission.** Authentication answers *who* (`request.user`, from the session). Permission
  answers *may they* (`IsAuthenticated` is our default; `AllowAny` is explicit on public views). 401 means "who are
  you?" and 403 means "I know who you are, and no".
- **Why 401 needed a subclass.** DRF returns 401 only if the authentication class supplies a `WWW-Authenticate`
  header. `SessionAuthenticationWith401.authenticate_header()` provides one.
- **CSRF.** Browsers attach cookies to every request to our domain, even when the request is triggered by another
  site. So the session cookie alone can't prove the user *meant* to make a request. The CSRF token must also be sent
  in a header, and other sites can't read our cookies to copy it.
- **DRF and CSRF.** DRF exempts API views from Django's CSRF middleware and checks CSRF only inside
  `SessionAuthentication`, i.e. only for logged-in users. Logged-out endpoints (login, register) must check it
  themselves, or "login CSRF" is possible.
- **Session fixation and token rotation.** `login()` issues a new session key and a new CSRF token, so anything an
  attacker learned or planted before login becomes useless.
- **Password storage.** `create_user()` stores `pbkdf2_sha256$<iterations>$<salt>$<hash>`, never the password.
  `AUTH_PASSWORD_VALIDATORS` run only when you call `validate_password()`, which is what `RegisterSerializer` does.

## 4. Common mistakes

1. **Testing CSRF with the default test client.** Django's test clients skip CSRF checks unless you pass
   `enforce_csrf_checks=True`. Every CSRF test "passes", even with no protection at all.
2. **Creating users with `User.objects.create(password=...)`.** That stores the plain text, and login will never work.
   Use `create_user()` or `set_password()`.
3. **Assuming `IsAuthenticated` returns 401.** With session auth alone, DRF returns 403 unless the authentication class
   provides an `authenticate_header()`.

## 5. Quiz

1. Why does `LoginView` call `check_csrf()` itself, when `MeView` and future watchlist views don't?
2. After a successful login, why does an X-CSRFToken value fetched *before* login stop working?
3. What is stored in the `sessionid` cookie, and what is stored in the database?
4. Why is `sessionid` HttpOnly but `csrftoken` is not?
5. A user enters the right username and a wrong password. What does the API return, and why doesn't it say
   "wrong password"?

## 6. Own-it review

Today's Own-it task: add `first_name` to `register` and to the `me` response. Ask for a review when done.

---

## Answers

1. DRF checks CSRF inside `SessionAuthentication.authenticate()`, and only once it has found a logged-in user. Login
   and register are called while logged out, so nothing would check them. Views for logged-in users (`me`, watchlists)
   are already covered by DRF.
2. `login()` calls Django's `rotate_token()`, which replaces the CSRF secret. Tokens derived from the old secret no
   longer match the new cookie. Clients must read the `csrftoken` cookie again after logging in.
3. The cookie holds only a random session key. The database row (`django_session`) holds the session data, including
   `_auth_user_id`, and an expiry date.
4. `sessionid` is the user's identity, and JavaScript never needs it, so hiding it from scripts limits the damage of
   an XSS bug. `csrftoken` must be readable by the UI's JavaScript to copy it into the `X-CSRFToken` header.
5. 400 `{"non_field_errors": ["Invalid username or password."]}`. The same message for an unknown user stops attackers
   from using the login form to discover which usernames exist.

---

Suggested commit for Day 3:

```
Day 3: custom User model, session auth API with CSRF, 401/403 handling and tests
```

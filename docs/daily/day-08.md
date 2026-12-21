# Day 8: Watchlists API

## 1. Summary

Users can now save **watchlists**: rules like "Avengers: Doomsday in Chennai, IMAX only, 24–26 December, tell me
when seats come back or it sells out". They're stored in a new `watchlists` app as `Subscription` rows and managed
through `/api/watchlists/`.

- Every field except the city is optional. Empty means "any", and that is how Day 11 will match change events.
- The API only ever shows you your own watchlists. Anyone else's id gives a 404, exactly like an id that doesn't
  exist.
- Bad input comes back as field errors in the Day 6 format: dates backwards, a theatre in another city, an unknown
  event type.
- `seed_data --reset` now updates cities, movies and theatres in place, so a demo refresh can't break or delete
  anyone's watchlists.

## 2. Request walkthrough: `POST /api/watchlists/`

The browser sends (logged in, with the CSRF token):

```http
POST /api/watchlists/
Cookie: sessionid=…; csrftoken=…
X-CSRFToken: …
Content-Type: application/json

{"city": 19, "theatre": 109, "movie": 37, "format": "IMAX_2D", "event_types": ["sold_out", "sold_out"]}
```

1. **URL.** `config/urls.py` includes `watchlists.urls` under `api/`. There, `SimpleRouter` has registered
   `SubscriptionViewSet` as `watchlists`, so `POST /api/watchlists/` maps to the viewset's `create` action.
2. **Authentication.** DRF runs `SessionAuthenticationWith401` (`accounts/authentication.py`, from the settings):
   - it reads the session cookie and loads the user (1 query for the session, 1 for the user);
   - because the login came from a cookie, it also **checks the CSRF token**. A missing token gives 403.
3. **Permission.** `IsAuthenticated` on the viewset. A visitor who isn't logged in gets 401 here, and the view
   never runs.
4. **Throttle.** `UserRateThrottle` counts the request (240/min per user, from Day 6).
5. **View.** `ModelViewSet.create()` (from DRF's `CreateModelMixin`) builds
   `SubscriptionSerializer(data=request.data)` and calls `is_valid(raise_exception=True)`.
6. **Serializer, field by field** (`watchlists/serializers.py`):
   - `city`, `movie`, `theatre` are `PrimaryKeyRelatedField`s. Each looks up its id (1 query each), and an unknown
     id becomes a field error.
   - `format` must be one of `Showtime.Format`.
   - `event_types` is a `ListField` of `ChoiceField`s. Then `validate_event_types()` removes the duplicate:
     `["sold_out"]`.
7. **Serializer, cross-field rules.** `validate()` takes each value from the request, or from `self.instance` on
   PATCH:
   - `date_to >= date_from`;
   - `theatre.city_id == city.id`.

   The errors are collected into one dict, so each message lands under its own field.
8. **Invalid?** `ValidationError` is raised. Day 6's `core.exceptions.api_exception_handler` turns it into
   `400 {"error": {"code": "validation_error", "message": …, "fields": {"theatre": [...]}}}`.
9. **Valid.** `perform_create()` calls `serializer.save(user=request.user)`, so the owner comes from the session,
   never from the JSON. A `"user"` key in the body is simply ignored, because it isn't a serializer field.
10. **Model and database.** `Subscription.objects.create(...)` runs
    `INSERT INTO watchlists_subscription (...) VALUES (...)`:
    - `event_types` is stored as a PostgreSQL array: `'{sold_out}'`;
    - `created_at` comes from `auto_now_add`;
    - the `CHECK (date_to >= date_from)` constraint guards the row as a backstop.
11. **Response.** The serializer renders the saved object. `city_name`, `movie_title` and `theatre_name` come from
    the objects the serializer already looked up. The result is `201 Created` with the JSON body.

A `GET /api/watchlists/` goes through steps 1–4, then `get_queryset()`:

```python
Subscription.objects.filter(user=request.user).select_related("city", "movie", "theatre")
```

That's one `COUNT(*)` and one `SELECT … JOIN … JOIN … JOIN` for the page, the same 2 queries for 1 watchlist or
1,000.

## 3. Key concepts

- **Ownership through `get_queryset()`.**
  - DRF's `get_object()` (used by retrieve, update and delete) looks the id up *inside* `get_queryset()`.
  - Filtering by `request.user` there protects every action at once. An id that isn't yours is "not found", so
    there's no separate permission check to forget.
- **404, not 403, for other people's objects.**
  - A 403 says "this exists, but you can't have it", which lets anyone probe which ids exist.
  - `test_404_for_someone_elses_id_looks_the_same_as_for_a_missing_id` checks the two responses are identical.
- **Server-set fields (`perform_create`).** The owner is not a serializer field, so clients can't set it. The view
  injects it with `serializer.save(user=request.user)`.
- **Cross-field validation and PATCH.**
  - `validate_<field>()` sees one value; `validate(attrs)` sees them all.
  - With `partial=True`, `attrs` holds only what was sent, so cross-field rules must fall back to `self.instance`.
    Otherwise `PATCH {"date_to": "<before date_from>"}` would slip through.
- **`ArrayField`.**
  - A list stored in one PostgreSQL column (`varchar(30)[]`). It's fine for a short, fixed set of choices you
    filter on.
  - You can query inside it: `event_types__contains=["sold_out"]`.
  - `default=list` (the function), never `default=[]`: that would be one shared list object.
- **`on_delete` is a product decision.**
  - CASCADE: user to watchlists. They're personal and go with the account.
  - PROTECT: city, movie or theatre to watchlists. Shared catalogue data must never silently delete what users
    saved.
  - That's why `seed_data --reset` now **upserts** (`INSERT … ON CONFLICT (source, external_id) DO UPDATE`).
- **Defence in depth.** The serializer gives friendly field errors. The `CheckConstraint` stops bad dates even from
  code that skips the API, such as the admin, the shell or a future import.

## 4. Common mistakes

1. **Protecting only the list.**
   - Filtering `list()` by user but leaving `queryset = Subscription.objects.all()` for the detail routes lets
     anyone read or delete `/api/watchlists/<any id>/`.
   - Put the filter in `get_queryset()`, so every action uses it.
2. **Taking the owner from the request body.**
   - A `user` field in the serializer, even with a default, invites `{"user": <someone else>}`.
   - Leave it out and set it in `perform_create()`.
3. **Cross-field validation that only looks at `attrs`.** It works for POST and silently fails for PATCH. Always
   ask "what will the value be *after* saving?".

## 5. Quiz

1. Ravi sends `DELETE /api/watchlists/7/`, and watchlist 7 belongs to Asha. What does he get, and which line of
   code makes that happen?
2. Why does the API answer 404 instead of 403 in question 1?
3. A client sends `{"city": 3, "user": 12}` to `POST /api/watchlists/`. Whose watchlist is created, and why?
4. A watchlist has `date_from = 2026-12-26`. The client sends `PATCH {"date_to": "2026-12-24"}`. Walk through
   `validate()`: what are `date_from` and `date_to` inside it, and what is the response?
5. Why did adding `on_delete=PROTECT` on `Subscription.movie` force a change to `seed_data --reset`, and what does
   `--reset` do now?

## Answers

1. **404 Not Found**, and the watchlist is untouched. `get_queryset()` returns
   `Subscription.objects.filter(user=self.request.user)`. `get_object()` searches only those rows for id 7, finds
   none, and raises `Http404`. The exception handler turns that into
   `{"error": {"code": "not_found", ...}}`.
2. A 403 would confirm that watchlist 7 exists. With 404, someone else's id and a never-used id look identical (the
   test compares the two responses), so nobody can learn anything by trying ids.
3. The **logged-in user's** watchlist. `user` is not a serializer field, so `"user": 12` is ignored, and
   `perform_create()` saves with `user=request.user`.
4. `attrs` is `{"date_to": date(2026, 12, 24)}`. `value_of("date_from", attrs)` isn't in `attrs`, so it uses
   `self.instance.date_from = 2026-12-26`. So `date_to < date_from`, which gives
   `400 {"error": {..., "fields": {"date_to": ["The end date can't be before the start date."]}}}`, and nothing is
   saved.
5. The old `--reset` deleted every seed movie and created new ones (with new ids).
   - With PROTECT, the delete fails as soon as any watchlist points at a seed movie. With CASCADE it would have
     deleted those watchlists.
   - Now `--reset` replaces only the showtimes, and **upserts** cities, movies and theatres by
     `(source, external_id)`, so their ids never change.
   - A seed row that's no longer listed is deleted, unless a watchlist still uses it. Then the command stops with
     "still used by …" and the whole transaction rolls back.

## 6. Own-it review

Today's Own-it task is to cap each user at 20 active watchlists with a clear validation error.

**Done on Day 9, at the developer's request.** See `SubscriptionSerializer.check_active_limit()` and the "At most 20
active watchlists" tests in `watchlists/tests/test_api.py`. `docs/daily/day-09.md` (Own-it review) explains where
the check lives, the error it returns, and the one known gap: two simultaneous requests.

Questions to check your understanding:
- Why does the check live in the serializer and not in `perform_create()`? (Hint: resuming a paused watchlist is a
  PATCH.)
- Why is a user at the limit still allowed to *edit* an active watchlist?
- Which test would fail if the comparison were `>` instead of `>=`?

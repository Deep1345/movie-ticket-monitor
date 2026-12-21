# Day 10: Events and notifications API

## 1. Summary

The data model for alerts now exists, with an API to read them:
- **`ChangeEvent`** records *what changed*, e.g. "seats are available again for King at PVR Sathyam, Thursday
  7:05 pm".
- **`Notification`** records *who was told*: one row per matching watchlist, with `is_read`.

The database guarantees "exactly once": the same change can't be saved twice (unique `event_key`), and a watchlist
can't be told about the same event twice (unique subscription + event).

Users get four endpoints:
- their notifications, newest first, filterable with `?unread=` and `?after_id=`;
- an unread count for the badge;
- mark one as read;
- mark all as read.

Every endpoint only ever touches the logged-in user's own rows.

Nothing *creates* events yet. That's Day 11's `alerts/services.py`.

## 2. Request walkthrough: `GET /api/notifications/?unread=true&after_id=40`

1. **URL.** `config/urls.py` includes `alerts.urls`, where `SimpleRouter` registered `NotificationViewSet` as
   `notifications`. The `list` action handles it.
2. **Authentication and permission.** `SessionAuthenticationWith401` loads the user from the session cookie
   (2 queries: session, user). `IsAuthenticated` returns 401 for anonymous visitors. The throttle counts the
   request in Redis.
3. **`get_queryset()`.** It returns `Notification.objects.filter(user=request.user)` with
   `select_related("event__city", "event__movie", "event__theatre__city", "event__showtime")`. This is a lazy
   queryset: no SQL runs yet.
4. **Filters.** `NotificationFilter`:
   - `?unread=true` becomes `filter_unread()`, which adds `is_read = false`;
   - `?after_id=40` becomes `id > 40`;
   - an invalid value (`?unread=maybe`, `?after_id=abc`) gives 400 with a field error.
5. **Ordering and pagination.** `Meta.ordering = ["-id"]` gives newest first. `PageNumberPagination` runs
   `SELECT COUNT(*)` and then the page with `LIMIT 20`. That's one `SELECT` with 5 JOINs, which can use the index
   `notification_user_newest (user_id, id DESC)`.
6. **Serializer.** `NotificationSerializer` builds the response:
   - `message` comes from `event.describe()`, e.g. "King · PVR Sathyam, Chennai · Thu 24 Dec, 7:05 pm", with the
     time converted to Indian time;
   - the nested `event` comes from `CitySerializer`, `MovieSummarySerializer`, `TheatreSummarySerializer` and
     `ShowtimeBriefSerializer`;
   - everything was loaded in step 5, so there are no extra queries.
7. **Response.** `200 {"count": …, "next": …, "previous": …, "results": [...]}`. That's 4 queries in total,
   whether the page holds 1 notification or 20.

`POST /api/notifications/41/read/` goes through the same steps 1–3, plus the CSRF check, because it's a write with
a session cookie. Then:
- `get_object()` looks for id 41 *inside the user's own queryset*. Not found gives 404.
- If the notification is unread: `UPDATE … SET is_read = true` (`save(update_fields=["is_read"])`).
- It returns 200 with the notification. A second call finds it already read, changes nothing, and still returns 200.

## 3. Key concepts

- **Events vs notifications.** One event can produce many notifications (one per matching watchlist).
  - Keeping them separate means the change is stored once.
  - Each user's "read" state is their own.
- **Idempotency through unique constraints.**
  - Retries and duplicate workers are normal in background systems. "Check whether it exists, then insert" in
    Python has a race: two workers can both see "doesn't exist" and both insert.
  - A unique constraint makes the database refuse the second insert. With `bulk_create(ignore_conflicts=True)`
    the duplicate is quietly skipped (`ON CONFLICT DO NOTHING`).
- **Partial index.**
  - `Index(fields=["user"], condition=Q(is_read=False))` holds only unread rows.
  - The badge query (`WHERE user_id = X AND NOT is_read`) runs every few seconds for every user. Its index stays
    tiny, however many read notifications pile up.
- **`@action`.** Extra endpoints on a viewset. `detail=True` gives `/notifications/{id}/read/`; `detail=False`
  gives `/notifications/read-all/`. `url_path` sets the URL segment (`unread-count`).
- **`queryset.update()` vs `save()`.**
  - `read-all` uses one `UPDATE … WHERE user_id = X AND NOT is_read` and returns how many rows changed.
  - `save()` would need to load every row first. Remember that `update()` skips signals and `save()` logic.
- **`after_id` instead of a timestamp.**
  - Ids only grow, and are unique, so "give me everything after id 40" never misses or repeats a row.
  - With times, two rows in the same millisecond could be missed. Day 20's WebSocket reconnect relies on this.
- **`on_delete` is about history.**
  - The showtime link is `SET_NULL`, because `seed_data --reset` replaces showtimes and users must keep their
    alerts.
  - The watchlist link is `SET_NULL`, because deleting a watchlist keeps past alerts.
  - The user link is `CASCADE`, because a deleted account takes its alerts with it.

## 4. Common mistakes

1. **Filtering by owner only in `list()`.** `read` and future detail actions use `get_object()`, which searches
   `get_queryset()`. Put the owner filter there, and use the same filter in custom actions that build their own
   queries (`unread_count`, `read_all`).
2. **Lenient filters.**
   - django-filter's `BooleanFilter` turns an unknown value like `?unread=yes` into "no filter", so the client
     silently gets everything.
   - For values the client must get right, use a filter with explicit choices, so a typo is a 400.
3. **Non-idempotent "mark as read".** Toggling `is_read = not is_read`, or returning 409 when it's already read,
   breaks retries and double clicks. "Make it read" is safe to repeat.

## 5. Quiz

1. Why are `ChangeEvent` and `Notification` separate tables instead of one "alerts" table?
2. Two workers process the same "seats available" change at the same moment, and both call
   `Notification.objects.bulk_create([...], ignore_conflicts=True)` for Asha's watchlist. How many notifications
   does Asha get, and what in the database decides that?
3. Ravi sends `POST /api/notifications/41/read/`, and notification 41 belongs to Asha. Trace what happens.
4. The UI has shown notifications up to id 57, then the connection drops for a minute. What request catches it up,
   and why is `after_id` better than "everything since 12:31:05"?
5. An admin runs `seed_data --reset`, which deletes and recreates every showtime. What happens to existing
   notifications, and why?

## Answers

1. One event can matter to many users. With separate tables the change is stored once (with its unique
   `event_key`), and each user gets their own notification row with their own `is_read`. One table would repeat
   the event's data per user, and couldn't enforce "this change is recorded once".
2. **One.** The unique constraint `notification_once_per_subscription` on (subscription, event) means only one row
   can exist. The second worker's insert hits the conflict, and `ignore_conflicts=True` (`ON CONFLICT DO NOTHING`)
   skips it without an error.
3. These steps happen in order:
   1. The session gives the user Ravi; the CSRF token is checked.
   2. `read()` calls `get_object()`, which searches
      `Notification.objects.filter(user=ravi)` for id 41. Nothing is found.
   3. `Http404` is raised. The exception handler returns `404 {"error": {"code": "not_found", ...}}`.

   Asha's notification is unchanged, and Ravi can't even tell that id 41 exists.
4. `GET /api/notifications/?after_id=57` returns exactly the rows with a larger id, newest first. Ids are unique
   and only grow, so nothing is missed and nothing repeats. Timestamps can tie, and clocks on different servers can
   disagree, so "since 12:31:05" could skip or repeat alerts.
5. The notifications stay. Each event's `showtime` becomes NULL (`on_delete=SET_NULL`), and its city, movie and
   theatre links are untouched. The API shows the alert with `"showtime": null`, and the message without the time.
   CASCADE would have deleted every user's alerts, and PROTECT would have made the reset fail.

## 6. Own-it review

Today's Own-it is the `?type=` filter on notifications, e.g. `?type=sold_out`. It's in the API contract
(`/api/notifications/?unread=&after_id=&type=`) and left for you. Hints:
- `alerts/filters.py` is the place. The type lives on the event, so the filter's `field_name` follows the
  relation.
- Use a filter with fixed choices (`EventType.choices`), so an unknown type is a 400 field error, not a silent
  "everything", like `unread` today.
- Tests: `?type=sold_out` returns only sold-out alerts; it combines with `unread`; `?type=party` gives a 400 with
  `type` in `fields`; and the API docs list it.

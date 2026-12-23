# Day 14b: Theatre managers

## 1. Summary

**A second role: the theatre manager.** A manager signs in like anyone else, sees a **Manage** link, and can change
their own theatres' shows: add a show, mark it filling fast or sold out, reopen it with seats, cancel it, edit price,
seats or screen, and delete a mistake nobody was alerted about.

**Every change goes through the alert pipeline** built on Day 11, `record_change()`. So it alerts exactly the users
whose watchlists match, in the app and on Telegram, and the page says how many alerts it sent. Testing alerts no longer
needs `simulate_change`.

## 2. Request walkthrough: a manager presses "Sold out"

1. **The browser** sends `POST /api/manage/showtimes/324145/status/` with `{"status": "sold_out"}`, the session cookie
   and the CSRF token.
2. **Middleware:** `RequestIDMiddleware` gives the request an id (Day 13); the session and CSRF checks run.
3. **`ManagedShowtimeViewSet.status()`** (`theatre_managers/views.py`):
   - `IsTheatreManager` checks that the user has at least one `TheatreManager` row (otherwise 403);
   - the `manage` throttle counts this write;
   - `get_object()` looks for show 324145 **among the manager's own shows only**, so another theatre's show is a
     404, as if it didn't exist;
   - `StatusChangeSerializer` validates the body.
4. **`services.change_status()`** opens a transaction:
   - `select_for_update()` locks the show's row, so a second manager acting at the same moment waits;
   - `ensure_changeable()` refuses shows that have started or were cancelled (409);
   - for "sold out", seats go to 0.
5. **`record_change()`** (in the same transaction) saves the new state:
   - `detect_changes()` gives `sold_out`;
   - the cooldown check passes, a `ChangeEvent` is saved, and `match_subscriptions()` finds the matching watchlists;
   - one `Notification` is created per watchlist;
   - Telegram copies are queued and sent after the commit.
6. **`_log()`** writes `manager mumbai.manager: status showtime 324145`, with the request id and the alert count.
7. **The response** is `{"showtime": {..., "status": "sold_out", "alerts_sent": 2}, "alerts": {"events": ["sold_out"],
   "notifications": 1}}`. The page shows `Marked sold out. "Sold out": 1 alert sent`.
8. **On the user's side,** within 15 seconds the bell's poll sees the new unread count, and the alert appears on
   `/alerts`.

## 3. Key concepts

- **Roles as data.** Being a manager isn't a field on User; it's "has at least one `TheatreManager` row". That also
  answers *which* theatres. Django's groups and permissions say *what* someone may do, but not *to which rows*.
- **Object-level permissions by queryset.** Every manager query starts from `managed_showtimes(user)`. Another
  theatre's show isn't refused, it is simply not found (404). That also hides whether it exists.
- **One write path.** The manager API, `simulate_change` and the future provider sync all call `record_change()`. The
  alert rules (cooldown, uniqueness, matching, Telegram) live in one place, so a new caller gets them for free.
- **State machines.** A show's status only moves along allowed paths:
  - from available, it can go to filling fast, sold out or cancelled;
  - from sold out, it can be reopened (with seats);
  - cancelled is final.
  The server enforces this; the UI only offers the buttons that fit.
- **Locking before checking.** The status rules are checked *after* `select_for_update()`. Checking first would let two
  managers both see "available", and one could sell out a show the other just cancelled.
- **Soft vs hard delete.** Deleting a show people were told about would make it silently vanish for them. Cancelling
  keeps the history and tells them. Hard delete is only for mistakes nobody saw.

## 4. Common mistakes

1. **Checking permission on the object after fetching it from all rows.** `Showtime.objects.get(pk=id)`, then
   `if show.theatre not in mine: 403` works, but it leaks that the show exists, and it's easy to forget in one action.
   Scope the queryset instead.
2. **`.distinct()` with a default ordering.** `Showtime.Meta.ordering = ["start_time"]` adds `start_time` to `SELECT
   DISTINCT`, so "distinct screen names" came back once per show. Call `.order_by()` with nothing first. We hit this
   today.
3. **Changing DRF throttle rates with `settings` in tests.** DRF copies the rates onto `SimpleRateThrottle` at import
   time, so the change is ignored and the test passes without testing anything. Patch `THROTTLE_RATES`, and include a
   control request that *does* get throttled. Our Day 13 health test had this bug; it's fixed now.

## 5. Quiz

1. Why does another manager's show answer 404 and not 403?
2. Two managers press "Sold out" and "Cancel show" on the same show at the same moment. What happens, step by step?
3. Why can't a manager delete a show that has `alerts_sent > 0`, and what should they do instead?
4. A manager marks a show filling fast, then available, then filling fast again within 5 minutes. How many "Filling
   fast" alerts does a watcher get, and which rule decides that?
5. Why is `create_demo_managers` given its password through an environment variable, not a command-line argument?

## 6. Own-it review

Own it: let a manager change a show's start time. Decide which alert it should send (a new type? cancelled plus new
showtime?) and why. Ask for a review when you've tried it.

---

## Answers

1. The queryset only contains the manager's own shows, so the lookup finds nothing. A 403 would confirm that the show
   exists and belongs to someone else.
2. Both requests reach `select_for_update()`. One gets the row lock and the other waits.
   - If "Sold out" goes first, it commits sold out and its alert. "Cancel" then locks the row, sees sold out (still
     changeable), cancels it, and sends a "Cancelled" alert.
   - If "Cancel" goes first, the "Sold out" request then sees a cancelled show and gets 409 `show_locked`.
3. People have already been told about it. Deleting would make the show disappear without a word. Cancel it instead:
   that sends a "Cancelled" alert and keeps the history.
4. One. `_cooling_down()` allows the same kind of change on the same show at most once every 10 minutes. The second
   "Filling fast" is saved as the show's state, but no new event or alert is made. (Going back to available never
   alerts anyway.)
5. Command-line arguments end up in shell history and in the process list (`ps`). An environment variable read from
   the git-ignored `.env` does neither, and the password is never in the code or the output.

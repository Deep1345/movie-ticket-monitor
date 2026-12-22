# Day 11: Core alert logic in services.py

## 1. Summary

The project can now turn a showtime change into alerts. `backend/alerts/services.py` has three functions:
- **`detect_changes(old, new)`** works out *what* changed. It is pure: no database, no clock.
- **`match_subscriptions(event)`** finds *whose* watchlists the change fits, in one SQL query.
- **`record_change(data)`** saves a show's new state, its events and their notifications, all in one transaction.

"Exactly once" is guaranteed three ways: a row lock, a 10-minute cooldown, and the unique constraints from Day 10.

`manage.py simulate_change` lets you make a change by hand and watch the alerts appear. It calls the same
`record_change()` that the provider sync will call on Day 18.

## 2. Request walkthrough: `manage.py simulate_change --type sell_out --city chennai`

This one is a command, not an HTTP request. The path through the code is the same one an API view or a Celery
task would take.

1. **The command.** `alerts/management/commands/simulate_change.py`, `Command.handle()`:
   - finds the city by slug;
   - `pick_showtime()` picks a random upcoming show whose status is available or filling fast;
   - `changed()` builds `ShowtimeData.from_showtime(show, status="sold_out", seats_left=0)`;
   - then it calls `record_change(data)`. The command contains no alert rules.
2. **`record_change()` starts.**
   - `_check()` rejects an unknown status or negative seats before touching the database.
   - `transaction.atomic()` opens a transaction (`BEGIN`).
3. **The lock.** `_lock_or_create()` runs
   `SELECT … FROM catalog_showtime WHERE source=… AND external_id=… FOR UPDATE`.
   - Any other `record_change()` for this show now waits at this line until we commit.
   - `old = ShowtimeState(id, "available", 87)`.
4. **Save the new state.** The values are copied onto the row and saved with `UPDATE catalog_showtime …`. The
   `post_save` signal bumps the catalogue cache version (Day 9), so the website shows "Sold out" straight away.
5. **What changed?** `detect_changes(old, new, at=now)` returns one `DetectedChange("sold_out", "available",
   "sold_out", key)`, where `key = sha256("sold_out|<id>|sold_out|<10-minute slot>")`.
6. **Cooldown.** `_cooling_down()` runs `SELECT 1 FROM alerts_changeevent WHERE showtime_id=… AND
   type='sold_out' AND created_at > now − 10 min`. There is none, so the change goes ahead.
7. **Save the event.** `_save_event()` calls `ChangeEvent.objects.get_or_create(event_key=key, defaults=…)`.
   That's a `SELECT`, then an `INSERT` inside a savepoint. If the key already existed, someone already recorded
   this change, and we stop here for this event.
8. **Who cares?** `match_subscriptions(event)` runs one `SELECT` on `watchlists_subscription`:
   - `is_active`, the city, and `created_at <= event.created_at`;
   - `(movie_id IS NULL OR movie_id = …)`, the same for theatre;
   - `(format = '' OR format = '2D')`, the date range;
   - `(event_types = '{}' OR event_types @> '{sold_out}')`.
9. **Notify.** `_notify()` calls `Notification.objects.bulk_create([...], ignore_conflicts=True)`. That's one
   `INSERT … ON CONFLICT DO NOTHING` for all the matching watchlists.
10. **Commit.** Leaving `atomic()` commits everything at once, and the row lock is released. The function logs
    one line and returns `ChangeResult(showtime, created=False, events=[…], notifications=2)`. The command
    prints it.

The user then sees it through Day 10's `GET /api/notifications/` (the UI comes on Day 13).

## 3. Key concepts

- **Services layer.** All the rules live in `alerts/services.py`.
  - Commands, views, Celery tasks and the provider sync only call `record_change()`. They never create events
    themselves.
  - So there is one place to read, test and fix, and every caller behaves the same.
- **Pure functions.** `detect_changes` only looks at its arguments, and even the time is passed in (`at=`).
  - Same input, same output: 26 tests run without a database in a fraction of a second.
  - The database-heavy parts stay small.
- **`select_for_update()` (row locks).** `SELECT … FOR UPDATE` locks the row until the transaction ends.
  - Two updates to one show run one after the other, not interleaved.
  - The second one reads the first one's *result*: "already sold out", so there's nothing new to report.
  - Without the lock, both could read "available" and both report "sold out".
- **Creating a row that doesn't exist yet.** You can't lock a row that isn't there.
  - The unique (source, external_id) constraint decides the race: one INSERT wins.
  - The loser gets an `IntegrityError` inside its savepoint (the inner `atomic()`), then locks the winner's row.
- **Savepoints.** An `atomic()` inside another `atomic()` is a savepoint.
  - If it fails, only that part is rolled back, and the outer transaction can carry on.
  - In PostgreSQL, *any* failed statement without a savepoint breaks the whole transaction.
- **Idempotency keys.** `event_key` is a fingerprint of the change.
  - The unique constraint turns "saved twice" into "saved once".
  - The 10-minute time slot in the key lets a genuine repeat days later through.
- **`bulk_create(ignore_conflicts=True)`.** One `INSERT … ON CONFLICT DO NOTHING` for many rows.
  - Duplicates are skipped by the database instead of raising.
  - The catch: rows created this way don't get their ids back.
- **Cooldown vs dedup.** These are two different problems:
  - dedup stops the *same* change being recorded twice (lock and `event_key`);
  - the cooldown stops a *real* but noisy back-and-forth (sold out ↔ available) from spamming people.
- **Matching with "empty = any".** Every optional field becomes `(field IS NULL OR field = value)`. PostgreSQL
  arrays give `event_types = '{}' OR event_types @> '{type}'`. It's all one query, however many watchlists exist.

## 4. Common mistakes

1. **Read, then write, without a lock.** `show = Showtime.objects.get(...)`, compare, `save()`. Two workers both
   read the old status and both create an alert. Either lock the row (`select_for_update()` inside `atomic()`) or
   let a unique constraint refuse the second write. We do both.
2. **Doing slow or outside work inside the transaction.** Sending a Telegram message inside `atomic()` holds the
   row lock while waiting on the network. Worse, if the transaction then rolls back, the message was already sent
   for something that never happened. Day 11b sends with `transaction.on_commit()`.
3. **An idempotency key that's too broad or too narrow.**
   - Too broad, like (type, showtime): a real repeat next week is refused forever.
   - Too narrow, like one containing the exact timestamp: a retry gets a new key and alerts twice.
   - The test is: "Should these two be the same alert?" The key must say yes exactly when you would.

## 5. Quiz

1. Why does `detect_changes` take `at=` instead of calling `timezone.now()` itself?
2. A show goes sold out → available → sold out within 4 minutes. How many alerts of each type are created, and
   which line of code decides that?
3. Two workers call `record_change()` for the same *existing* show at the same moment. Walk through what each one
   sees.
4. Why is `event_key` built with a 10-minute time slot, not just (type, showtime, new status)?
5. A user creates a watchlist at 10:05 for an event recorded at 10:00. Do they get a notification? Which part of
   `match_subscriptions` decides it, and why is that the right behaviour?

## 6. Own-it review

Not done yet. Today's Own-it is the "filling fast" rule, for example "under 20% of seats left". It decides the
`status` from `seats_left` before `record_change()` compares states. Ask for a review when you've written it.

---

## Answers

1. So it's a **pure** function: the same input always gives the same output. Tests can pick any moment (for
   example, either side of a time-slot boundary) without patching the clock, and nothing hidden changes the
   result.
2. **One "sold out" and one "seats available".** The second "sold out" is dropped by `_cooling_down()`: a
   `sold_out` event for this show already exists from the last 10 minutes. The show's status is still saved as
   sold out; only the alert is skipped.
3. Worker A runs `SELECT … FOR UPDATE` and gets the row; worker B's identical query **waits**. A saves "sold out",
   creates the event and notifications, and commits. Only then does B get the row, and it now reads "sold out".
   `detect_changes(sold_out, sold_out)` finds nothing, so B creates nothing.
4. Without the time part, the key for "show 42 sold out" would be the same forever. The unique constraint would
   then block a genuine sell-out next Friday. With the slot, a duplicate within the same slot is still refused.
   The cooldown keeps genuine repeats 10 or more minutes apart, so they land in a new slot and get a new key.
5. **No.** `created_at__lte=event.created_at` only matches watchlists that existed when the change happened. A
   watchlist means "from now on, tell me". A brand-new one shouldn't be flooded with old changes. To see what's
   showing now, the user looks at the catalogue pages.

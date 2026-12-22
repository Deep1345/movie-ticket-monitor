# Day 12: Testing the alert logic

## 1. Summary

The alert logic is now proven, not just written. You chose all 9 edge cases.
- 20 new tests cover dates (including the midnight trap between UTC and Indian time), combined filters, the
  cooldown's exact edges, replayed changes and the new-movie rules.
- Two new tests run **two real database connections at the same time**, to show that the row lock and the unique
  constraints really prevent double alerts.
- Every rule in `alerts/services.py` was broken on purpose, once each, and a test caught it every time.
- `alerts/services.py` is at 100% coverage.

## 2. Request walkthrough: two workers sell out the same show at once

From `test_two_updates_to_one_show_produce_one_event`, against real PostgreSQL:

1. **Two threads** wait at a `threading.Barrier`, then both call `record_change(data)`. Each thread has its own
   database connection, so these are two separate transactions, just like two gunicorn workers or two Celery
   tasks.
2. **Worker A:** `BEGIN`, then `SELECT … FROM catalog_showtime WHERE source=… AND external_id=… FOR UPDATE`. It
   gets the row and holds its lock. It reads `available`, saves `sold_out` (`UPDATE`, not committed yet), then
   calls `detect_changes` (slowed by 0.3 s in the test).
3. **Worker B:** `BEGIN`, then the same `SELECT … FOR UPDATE`. The row is locked by A, so **PostgreSQL makes B
   wait**. B is paused inside the database, not in Python.
4. **Worker A** saves the `ChangeEvent` and the notification, then `COMMIT`. The lock is released.
5. **Worker B** wakes up. Under READ COMMITTED, PostgreSQL re-reads the locked row and gives B the **latest
   committed version**: `sold_out`. B saves the same values, `detect_changes(sold_out, sold_out)` finds nothing,
   and B commits.
6. **Result:** one event and one notification. The test also checks the states the two workers saw,
   `[available, sold_out]`, which proves the lock (not luck, and not only the `event_key`) did it.

For a **brand-new** show, step 2 finds no row to lock. Both workers `INSERT`:
- B's insert **waits on the unique index** until A commits, then fails with `IntegrityError`.
- Because the insert ran in a savepoint (`with transaction.atomic()` inside the outer one), only the insert is
  undone.
- B then locks A's row and carries on as an update (`_lock_or_create`).

## 3. Key concepts

- **Transaction isolation levels.** How much one transaction sees of others' work while both are running.
  - **READ COMMITTED** (PostgreSQL's and Django's default):
    - each *statement* sees data committed before it started;
    - you never see uncommitted data;
    - two statements in one transaction can see different data, if someone committed in between.
  - **REPEATABLE READ:** the whole transaction sees one snapshot, taken at its first statement. If you try to
    update a row someone else changed since then, PostgreSQL raises a serialization error, and you retry.
  - **SERIALIZABLE:** as if the transactions ran one after another. PostgreSQL detects conflicting patterns and
    aborts one of them. It's the safest level, but every caller must be ready to retry.
- **Row locks** (`SELECT … FOR UPDATE`). They lock just the selected rows until commit or rollback.
  - Other `FOR UPDATE` selects and `UPDATE`s of those rows wait.
  - Plain `SELECT`s don't wait: readers aren't blocked (thanks to MVCC, below).
  - In Django: `Model.objects.select_for_update()`, which must be used inside `transaction.atomic()`.
- **Why READ COMMITTED + `FOR UPDATE` is enough here.** A worker that was waiting gets the row's newest
  committed version when the lock frees. So the "read, compare, write" in `record_change` acts on fresh data.
  - Without the lock, both would read `available` and both would decide "sold out is new".
  - Options: `nowait=True` (fail instead of waiting) and `skip_locked=True` (skip locked rows, useful for job
    queues).
- **MVCC.** PostgreSQL keeps several versions of a row, so readers see a consistent version without blocking
  writers. That's why the API can keep serving showtime pages while `record_change` holds locks.
- **Unique constraints under concurrency.** Two inserts of the same key: the second **waits** until the first
  commits (then fails) or rolls back (then succeeds). The database settles the race; your code only has to catch
  `IntegrityError`.
- **Savepoints.** In PostgreSQL, one failed statement aborts the whole transaction ("current transaction is
  aborted"). A nested `atomic()` creates a savepoint, so you can roll back just that statement and continue.
- **`transaction=True` tests.** Normal pytest-django tests wrap each test in a transaction that's rolled back at
  the end.
  - Other connections can never see that data, so they can't test races.
  - `transaction=True` really commits, then empties the tables afterwards. It's slower, so only use it for tests
    that need it.
- **Making a race certain.** The `Barrier` starts the threads together, and the 0.3 s sleep inside the
  transaction guarantees the overlap. A race test that only fails sometimes is worse than no test.
- **Testing the test (mutation testing).** Break the code on purpose. If no test fails, the test isn't testing
  that rule. That's how today found the late-night test passing for the wrong reason.

## 4. Common mistakes

1. **`select_for_update()` outside a transaction.** In autocommit mode the lock would be released as soon as the
   `SELECT` finishes, so Django raises `TransactionManagementError`. It only means something inside `atomic()`.
2. **Testing concurrency in a normal test.** Inside one wrapping transaction there's only one connection, so the
   "race" can't happen and the test passes for the wrong reason. Use `transaction=True`, real threads, and close
   each thread's connection (`connection.close()`).
3. **Checking the outcome instead of the mechanism.** "One event" was true even with the lock removed, because
   the unique `event_key` caught the duplicate. Assert something only the mechanism you're testing guarantees:
   here, the state the second worker *read*.

## 5. Quiz

1. In READ COMMITTED, worker B waits on `SELECT … FOR UPDATE` while A changes the row and commits. Which version
   of the row does B get: the one from when B's statement started, or A's?
2. Why does the concurrency test need `transaction=True`?
3. Two workers insert the same `(source, external_id)` at the same time. What exactly happens to the second
   insert, and why do we wrap it in `transaction.atomic()`?
4. With the row lock removed, the test still produced only one event. What stopped the second, and why isn't that
   enough on its own?
5. Why did the late-night test first pass even with `start_time.date()` (a UTC date) in the code?

## 6. Own-it review

Today's Own-it is to write one test completely by hand. Ask for a review when it's done.

---

## Answers

1. **A's committed version.** When a row-locking statement finds the row locked, it waits. Once A commits,
   READ COMMITTED re-checks and uses the newest committed version of that row. So B reads `sold_out` and finds
   nothing to report.
2. Normal tests run inside one transaction that's rolled back, and the test data is never committed. The threads
   use *other* connections, which would see an empty database and never actually compete for the row.
   `transaction=True` commits for real, so the two connections share data and locks like production does.
3. The second insert **waits** on the unique index until the first transaction finishes. It commits, so the second
   insert raises `IntegrityError`. Without a savepoint, that error would abort the whole transaction. The inner
   `atomic()` rolls back just the insert, and the worker then locks the existing row and continues as an update.
4. The unique `event_key`. The second worker computed the same key (same type, show, status and 10-minute slot),
   and `get_or_create` found the first event. It's not enough alone because the two changes could fall either
   side of a slot boundary, and get two keys. Also, without the lock, both workers would write the show at once
   with stale data.
5. The test handed `match_subscriptions` the show object it had just *built* with an Indian-time datetime, so
   `.date()` happened to give the Indian date. Real code loads showtimes from the database, which returns UTC.
   The test now reloads the show the same way.

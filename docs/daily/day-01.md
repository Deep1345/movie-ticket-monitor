# Day 1 — Catalogue models, admin and seed data

## 1. Summary

This morning the `catalog` app was empty. Now PostgreSQL has four tables (`catalog_city`, `catalog_movie`,
`catalog_theatre`, `catalog_showtime`), and each one is protected by a database-level unique constraint on
(`source`, `external_id`). That constraint is the foundation of safe re-imports later in the project. All four models
are browsable and editable in the Django admin, with filters, search and efficient list pages. A `seed_data` command
fills the catalogue with 1,680 repeatable synthetic showtimes, and 28 tests prove the constraints, delete rules,
`__str__` methods and the seed's determinism.

## 2. Request walkthrough

There is no API yet, so we trace the busiest admin page: **`GET /admin/catalog/showtime/?status__exact=sold_out`**.

1. **URL.** `backend/config/urls.py` sends `admin/` to `admin.site.urls`. The admin maps `catalog/showtime/` to the
   *changelist* view of the `ShowtimeAdmin` registered in `backend/catalog/admin.py` by `@admin.register(Showtime)`.
2. **Permission.** The admin checks that `request.user` is logged in, is staff, and has the "view showtime" permission.
3. **Building the query.** The changelist starts from `Showtime.objects.all()` and applies the following:
   - `list_filter`: the URL's `status__exact=sold_out` becomes `.filter(status="sold_out")`.
   - `list_select_related = ["movie", "theatre", "theatre__city"]`: becomes `.select_related(...)`, i.e. SQL `JOIN`s.
   - `Meta.ordering = ["start_time"]` in `backend/catalog/models.py`: becomes `ORDER BY start_time`.
   - Pagination: `LIMIT 100`.
4. **Database.** PostgreSQL runs roughly:
   ```sql
   SELECT showtime.*, movie.*, theatre.*, city.*
   FROM catalog_showtime showtime
   JOIN catalog_movie movie     ON movie.id = showtime.movie_id
   JOIN catalog_theatre theatre ON theatre.id = showtime.theatre_id
   JOIN catalog_city city       ON city.id = theatre.city_id
   WHERE showtime.status = 'sold_out'
   ORDER BY showtime.start_time
   LIMIT 100;
   ```
   It also runs a `COUNT(*)` for the "N results" line and small queries for the filter sidebar.
5. **Rendering.** For each row, the `list_display` columns are printed. The theatre column calls `Theatre.__str__`
   (`"Aurora Indiranagar, Bengaluru"`), which needs the city. That city is already loaded by the JOIN, so no extra
   query runs. `start_time` is converted from UTC to Asia/Kolkata for display.
6. **Response.** An HTML page. We measured it: **9 queries for 1 row, still 9 for 5 rows**.

## 3. Key concepts

- **Abstract base model.** `ProviderRecord` (in `catalog/models.py`) has `abstract = True`, so Django creates no table
  for it. Its fields and constraints are copied into each child. Child models must write `class Meta(ProviderRecord.Meta)`,
  or the constraint is silently lost.
- **Database constraints.** `UniqueConstraint(fields=["source", "external_id"])` is enforced by PostgreSQL itself, so
  it still holds when two processes insert at the same moment. A Python `if not exists(): create()` does not, because
  both processes can pass the check before either inserts. `PositiveIntegerField` similarly adds a `CHECK (seats_left >= 0)`.
- **`on_delete`.** `PROTECT` (Theatre → City) refuses the delete. `CASCADE` (Showtime → Movie/Theatre) deletes the
  children too. Pick based on "does the child make sense without the parent?" and "how bad is an accidental delete?".
- **Indexes.** The composite index (`theatre`, `start_time`) makes "this theatre's shows in time order" one index scan.
  It works for queries that filter on the *leftmost* column(s). You'll measure this with `EXPLAIN ANALYZE` on Day 5.
- **`TextChoices`.** `Showtime.Status.SOLD_OUT` stores `"sold_out"` and displays `"Sold out"`. Always compare with the
  enum (`== Showtime.Status.SOLD_OUT`), never with a typed string.
- **Time zones.** With `USE_TZ = True`, PostgreSQL stores UTC (`timestamp with time zone`). The seed builds times with
  `tzinfo=Asia/Kolkata`, so 10:00 IST is stored as 04:30 UTC, and `timezone.localtime()` converts it back.
- **Management commands.** `catalog/management/commands/seed_data.py` defines `Command(BaseCommand)`:
  `add_arguments` declares options and `handle` does the work. `call_command("seed_data", ...)` runs it from tests.
- **Deterministic randomness.** `random.Random(seed)` is a private random generator. Its numbers depend only on the
  seed and the order of calls, so iterating fixed lists gives identical data every run.
- **`bulk_create`.** It inserts many rows in one statement (1,680 showtimes in 4 queries). It skips `save()` and signals,
  which is fine for seeding. On PostgreSQL it still returns primary keys.

## 4. Common mistakes

1. **Overriding `Meta` in a child of an abstract model without inheriting it.** `class Meta: ordering = [...]` drops the
   parent's `constraints`, and no error tells you. Always write `class Meta(ProviderRecord.Meta):`.
2. **Using `FloatField` for money.** `0.1 + 0.2 != 0.3` in floating point. Use `DecimalField` and `Decimal("250.50")`
   (from a string, not from a float).
3. **Naive datetimes.** `datetime(2026, 12, 20, 19, 45)` without `tzinfo` triggers a "naive datetime" warning, and Django
   interprets it in `TIME_ZONE`. That is easy to get wrong when the server's zone differs. Always create aware datetimes.

## 5. Quiz

1. Why does `ProviderRecord` have `abstract = True`, and what table would exist if it didn't?
2. The constraint name is `"%(app_label)s_%(class)s_unique_source_external_id"`. What does PostgreSQL actually call it
   for `Movie`, and why can't it just be `"unique_source_external_id"`?
3. You try to delete a city in the admin and get an error. Which line in `models.py` causes that, and why is it there?
4. In `test_duplicate_source_and_external_id_is_rejected`, what would go wrong without `transaction.atomic()`?
5. You run `seed_data --reset --seed 42` today and again tomorrow. Is the data identical? Why or why not?

## 6. Own-it review

Today's Own-it task: add a `screen_name` field to `Showtime` (model, migration, admin). Ask for a review when done.

---

## Answers

1. So that Django creates no table for it and just copies its fields and constraints into each child model. Without
   `abstract`, Django would use *multi-table inheritance*: a separate `catalog_providerrecord` table joined to every
   child with a one-to-one link, which means an extra JOIN on every query.
2. `catalog_movie_unique_source_external_id`. Constraint names must be unique across the whole database, and four
   models share this one definition, so each needs its own name.
3. `city = models.ForeignKey(City, on_delete=models.PROTECT, ...)` on `Theatre`. It stops one accidental delete from
   wiping out every theatre (and, by cascade, every showtime) in a city.
4. The `IntegrityError` aborts the whole PostgreSQL transaction the test runs in. Any later query in that test (or the
   fixture teardown) would fail with "current transaction is aborted". The `atomic()` block creates a savepoint, so only
   the failed INSERT is rolled back.
5. No. Movie release dates and showtime dates are calculated from *today*, so everything shifts by one day. Within the
   same day, the same seed always gives identical data (that's what the test checks).

---

Suggested commit for Day 1:

```
Day 1: catalogue models, admin, seed_data command and tests
```

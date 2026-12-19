# Day 5 — PostgreSQL and ORM performance

## 1. Summary

This morning we had no way to see what SQL the API runs. Now:
- Every request in development logs its query count and time, and adds an `X-Query-Count` response header.
- A test shows the **N+1 problem** on purpose: 16 queries for 5 rows, 31 for 10. It also shows the `select_related` fix
  bringing that down to 1 query for any number of rows.
- `/api/cities/` returns `movie_count` and `theatre_count`, computed by PostgreSQL in the same query with
  `annotate(Count(..., distinct=True))`. Tests also give one example each of `aggregate`, `Q` and `F`.
- A new command, `manage.py explain_query`, prints PostgreSQL's query plan for the showtime list. It can also show the
  plan without the Day 1 indexes by dropping them inside a transaction that is rolled back.

There are 31 new tests (133 in total).

## 2. Request walkthrough

**`GET /api/cities/`** (as the home page sends it)

1. **Middleware (in).** In development, `QueryCountMiddleware` (`backend/core/middleware.py`) runs first.
   - It installs a `connection.execute_wrapper` that counts and times every SQL statement until the response is ready.
   - The session and auth middleware run after it. There's no `sessionid` cookie, so they run no queries.
2. **URL and view.** `config/urls.py` → `catalog.urls` → the router → `CityViewSet.list()`.
3. **Queryset.** `CityViewSet.get_queryset()` (`backend/catalog/views.py`) adds two annotations and `order_by("name")`.
4. **Pagination.** `PageNumberPagination` runs **query 1**: `SELECT COUNT(*) FROM (... GROUP BY city ...)`.
5. **Database.** **Query 2**:
   ```sql
   SELECT city.*, COUNT(DISTINCT showtime.movie_id) FILTER (WHERE start_time >= now AND status IN (...)),
          COUNT(DISTINCT theatre.id)
   FROM catalog_city LEFT JOIN catalog_theatre ... LEFT JOIN catalog_showtime ...
   GROUP BY city.id ORDER BY city.name LIMIT 20
   ```
   The joins are LEFT joins, so a city with no theatres still appears, with counts of 0.
6. **Serializer.** `CityWithCountsSerializer` reads `.movie_count` and `.theatre_count` from each City object. They're
   already there, so no extra queries are needed.
7. **Middleware (out).** The middleware sets `X-Query-Count: 2` and logs
   `INFO core.queries: GET /api/cities/ 200 | 2 queries in 5.3 ms`.

## 3. Key concepts

- **N+1 queries.** Accessing a related object (`showtime.movie`) that wasn't loaded runs one query per row. It's
  invisible in code, and grows with the data.
  - `select_related` (for ForeignKey/one-to-one) loads related objects with a JOIN in the same query.
  - `prefetch_related` (for many-valued relations) runs one extra `WHERE id IN (...)` query per relation.
- **Counting queries.** `connection.execute_wrapper()` wraps every SQL statement and works even with `DEBUG=False`.
  In tests, use `django_assert_num_queries(n)` or `CaptureQueriesContext`.
- **`annotate` vs `aggregate`.**
  - `annotate` adds a value to each row (`GROUP BY`), and you get objects back.
  - `aggregate` collapses everything into one dict.
- **`distinct=True`.** Several joins through one-to-many relations multiply rows. Counting without `DISTINCT` counts
  joined rows, not things.
- **`Q`.** A condition object. Combine with `&`, `|`, `~`. `Count(..., filter=Q(...))` becomes SQL
  `COUNT(...) FILTER (WHERE ...)`.
- **`F`.** A reference to another column of the same row, evaluated in SQL (`exclude(language=F("movie__language"))`).
- **Default ordering is dropped on GROUP BY.** Since Django 3.1, `Meta.ordering` is not applied to aggregation queries.
  Always add `order_by()` to annotated querysets that get paginated.
- **QuerySet caching.** A queryset stores its rows after first evaluation. A class-level `queryset` is shared, so take
  a fresh copy with `.all()` (DRF does this in `get_queryset()`).
- **Transactional DDL.** In PostgreSQL, `DROP INDEX` / `CREATE INDEX` inside a transaction are undone by a rollback.
  `explain_query --without-index` relies on that.

## 4. How to read a query plan

Run:

```bash
cd backend
../.venv/bin/python manage.py explain_query --compare
```

A plan is a **tree**. Each `->` line is a step (a "node"). Indented steps run first and feed their rows to the step
above them. **Read from the innermost (most indented) step outwards.**

Here is the "with index" plan from the real seeded data, shortened:

```
Limit  (cost=7.47..46.23 rows=20) (actual time=0.551..0.558 rows=20 loops=1)
  ->  Incremental Sort   Sort Key: start_time, id   Presorted Key: start_time
        ->  Nested Loop
              ->  Nested Loop
                    ->  Nested Loop
                          ->  Index Scan using showtime_movie_start_idx on catalog_showtime  (actual ... rows=25)
                                Index Cond: ((movie_id = 1) AND (start_time >= '2026-12-19 06:04:32+00'))
                          ->  Index Scan using catalog_movie_pkey on catalog_movie
                    ->  Memoize -> Index Scan using catalog_theatre_pkey on catalog_theatre   (loops=10)
              ->  Memoize -> Index Scan using catalog_city_pkey on catalog_city               (loops=5)
Execution Time: 0.842 ms
```

What each part means:

| You see | It means |
| --- | --- |
| `Seq Scan on t` | Read the **whole table**, row by row. Fine for tiny tables, bad for big ones when you want a few rows. |
| `Index Scan using idx` | Walk the index to the matching rows, then fetch each row. Rows come out in index order. |
| `Index Cond: (...)` | The part of the WHERE clause the **index** answered. |
| `Filter: (...)` + `Rows Removed by Filter: N` | Conditions checked **after** reading the row. A big N means wasted reading; often a sign an index is missing or has the wrong columns. |
| `Bitmap Index Scan` → `Bitmap Heap Scan` | Collect all matching row locations from an index first, then read the table pages in order. Used for "medium" numbers of rows. |
| `Nested Loop` | For each row of the outer step, look up matches in the inner step. Great when the outer side is small. |
| `Hash Join` | Load one side into an in-memory hash table, then stream the other side through it. Good for larger joins. |
| `Memoize` | Caches the inner lookups (here: the same theatre is looked up once, then `Hits` come from cache). |
| `Sort` / `top-N heapsort` | Sort the rows. `Incremental Sort` with `Presorted Key` means the input was already mostly sorted (thanks to the index). |
| `Limit` | Stop after N rows. With pre-sorted input, the steps below can stop early too. |
| `cost=7.47..46.23` | The planner's **estimate**, in made-up units: cost to the first row .. cost to the last row. Used to pick the plan. Not milliseconds. |
| `rows=20` (in the cost part) | Estimated rows. |
| `actual time=0.551..0.558 rows=20 loops=1` | What really happened (ANALYZE only): ms to first row .. ms to last row, **per loop**. Multiply by `loops`. |
| `Buffers: shared hit=69 read=0` | 8 kB pages touched: `hit` = already in memory, `read` = fetched from disk. The steadiest measure of work. |
| `Planning Time` / `Execution Time` | Time choosing the plan / time running it. |

**Warning signs:** a `Seq Scan` on a large table, big `Rows Removed by Filter`, estimated rows far from actual rows
(stale statistics: run `ANALYZE`), and a `Sort` of many rows just to keep a few.

### With vs without the Day 1 index

The query is the movie page: one movie's upcoming shows, earliest first, the first 20 (`LIMIT 20`).

**With `showtime_movie_start_idx (movie_id, start_time)`:**
- The index holds the movie's shows already **sorted by time**, so `Index Cond` answers both `movie_id = 1` and
  `start_time >= now`.
- Rows come out in order, and the `Limit` stops after 20 (25 were read because of ties).
- No real sort is needed: the `Incremental Sort` only orders the few rows that share a `start_time` by `id`.

**Without it** (`explain_query --without-index`):
- PostgreSQL falls back to Django's automatic `movie_id` index. It finds **all** 140 shows of the movie, including past
  ones, so the plan shows `Filter: start_time >= ...` with `Rows Removed by Filter: 23`.
- It then **sorts all 117** remaining rows just to keep 20.

**What the numbers say:**

| Data size | Plan | Time | Pages touched |
| --- | --- | --- | --- |
| 1,680 shows (our seed) | with index | 0.84 ms | 69 |
| 1,680 shows (our seed) | without | 0.52 ms | 18 |
| ~304,000 shows (experiment) | with index | **0.09 ms** | **58** |
| ~304,000 shows (experiment) | without | 12.5 ms | 2,041 |

- **At seed size, the index doesn't help.** The data is so small that reading it all is cheap. The "without" plan even
  touches fewer pages, because a hash join reads the tiny theatre table once instead of looking theatres up one by one.
- **At 300k rows, the index plan barely changes,** because it still reads about 25 rows. The other plan reads every
  show of the movie and sorts them, so it gets about 140× slower.

That's the real lesson: **an index's value is that its cost stays flat as the table grows.** Judge an index by rows
read and sort steps, not by milliseconds on a small dev database.

(The 300k experiment inserted copies of the seed shows, shifted by whole weeks, inside a transaction. It ran
`ANALYZE`, compared the plans, and rolled everything back. The database was untouched afterwards.)

## 5. Common mistakes

1. **Using a class-level queryset twice.** Its result cache means the second use runs **0 queries** and returns stale
   rows. Use `.all()` or `get_queryset()`.
2. **Counting across two joins without `distinct=True`.** You get inflated numbers that look plausible (Pune: 5
   "theatres" instead of 3).
3. **Paginating an annotated queryset without `order_by()`.** `Meta.ordering` is silently dropped, so pages can repeat
   or skip rows.
4. **`EXPLAIN ANALYZE` on a write.** ANALYZE really executes the statement. Wrap UPDATE/DELETE in a transaction you
   roll back.
5. **Judging an index on a tiny table.** PostgreSQL may ignore a good index on small data, and that's the right
   choice. Test with realistic volumes.

## 6. Quiz

1. The showtime list serializes movie, theatre and city. Without `select_related`, how many queries does a full page
   of 20 rows need?
2. Why does `City.objects.annotate(t=Count("theatres"), m=Count("theatres__showtimes__movie"))` report too many
   theatres?
3. Which would you use to get "total seats left across all shows today", `annotate` or `aggregate`? Why?
4. In a plan, you see `Seq Scan on catalog_showtime ... Rows Removed by Filter: 299000`. What does it tell you?
5. `explain_query --without-index` drops two indexes. Why are they still there afterwards, even if the command
   crashes halfway?

## 7. Own-it review

Today's Own-it task: write a query for "sold-out shows per theatre for tomorrow" and check its plan with the
`explain_query` helpers. For example, in `python manage.py shell`:

```python
from catalog.query_plans import explain
qs = ...  # your query
print(explain(qs))
```

Ask for a review when done.

---

## Answers

1. 61: one for the list, then for each of the 20 rows one each for movie, theatre and city. Plus the pagination
   `COUNT(*)`, that's 62. With `select_related` it's 2 (`COUNT` + one JOINed `SELECT`).
2. The second count joins showtimes, so each city row is repeated once per showtime (per theatre). `Count("theatres")`
   then counts the joined rows. Add `distinct=True` to both counts.
3. `aggregate(Sum("seats_left"))`, because you want **one** number for the whole filtered set, not a value per row.
4. PostgreSQL read the entire table and threw away almost every row. An index on the filtered columns (or a better
   ordering of columns in an existing index) would let it read only the rows it needs.
5. The drop happens inside `transaction.atomic()`, and `transaction.set_rollback(True)` in a `finally` block marks it
   to be undone. PostgreSQL DDL is transactional, so the rollback restores the indexes. An exception also makes
   `atomic` roll back.

---

Suggested commit for Day 5 (the UI redesign is also uncommitted and can go in its own commit first):

```
UI redesign: dark/light themes, generated posters, polished pages

Day 5: query logging, N+1 demo, city counts, explain_query

- core.QueryCountMiddleware (DEBUG only): per-request query count/time log + X-Query-Count header
- LOGGING config; LOG_SQL env flag to print every SQL statement
- N+1 demonstrated (1+3N queries) and fixed with select_related, in tests
- /api/cities/ movie_count and theatre_count via annotate(Count(distinct=True)); explicit ordering
- explain_query command: EXPLAIN (ANALYZE, BUFFERS) of the showtime list, with/without Day 1 indexes
- docs/daily/day-05.md: how to read a query plan
```

# Day 2 — Catalogue API with DRF and OpenAPI

## 1. Summary

This morning the catalogue existed only in the database and the admin. Now it has a public JSON API:
`/api/cities/`, `/api/movies/` (+ detail), `/api/theatres/` (+ detail) and `/api/showtimes/`, all paginated by 20,
with the contract's filters (`?city=`, `?search=`, `?language=`, `?movie=`, `?theatre=`, `?date=`, `?format=`).
Every list runs exactly **2 SQL queries** however many rows it returns, and tests enforce that. The API is
described automatically in an OpenAPI schema (`/api/schema/`) and is explorable in Swagger UI (`/api/docs/`).
Two product rules came out of review: movies "showing in a city" ignore cancelled shows, and showtimes that have
already started are never listed.

## 2. Request walkthrough

**`GET /api/showtimes/?city=delhi&date=2026-12-19`**

1. **URL routing.** `backend/config/urls.py` has `path("api/", include("catalog.urls"))`. In
   `backend/catalog/urls.py`, the `SimpleRouter` registered `"showtimes"` → `ShowtimeViewSet`, and a GET on the
   list URL maps to the viewset's `list` action.
2. **View setup.** DRF's `APIView` machinery runs authentication and permission checks (defaults for now; Day 3
   sets them deliberately) and parses the query parameters.
3. **`get_queryset()`** in `backend/catalog/views.py` starts from the class attribute
   `Showtime.objects.select_related("movie", "theatre__city").order_by("start_time", "id")` and adds
   `.filter(start_time__gte=timezone.now())`. This is lazy: no SQL runs yet.
4. **Filtering.** The `DjangoFilterBackend` (the global default in `REST_FRAMEWORK`) builds `ShowtimeFilter` from
   `backend/catalog/filters.py` with the query parameters. It validates them (a bad date or format becomes a **400**)
   and applies `.filter(theatre__city__slug="delhi")` and `.filter(start_time__date=date(2026, 12, 19))`.
   Because `USE_TZ = True`, the `__date` lookup converts `start_time` to Asia/Kolkata **inside the SQL**.
5. **Pagination.** `PageNumberPagination` (global, `PAGE_SIZE = 20`) runs **query 1**, `SELECT COUNT(*) ...`, then
   **query 2**, the real `SELECT ... JOIN catalog_movie ... JOIN catalog_theatre ... JOIN catalog_city ...
   WHERE ... ORDER BY start_time, id LIMIT 20`.
6. **Serialization.** `ShowtimeSerializer` (`backend/catalog/serializers.py`) turns each row into a dict. The nested
   `MovieSummarySerializer` and `TheatreSummarySerializer` read `showtime.movie` and `showtime.theatre.city`, which
   are already in memory thanks to `select_related`, so there are no extra queries. `start_time` is printed in IST
   (`+05:30`), and `price` as the string `"250.00"`.
7. **Response.** The paginator wraps the rows as `{"count", "next", "previous", "results"}`, and `JSONRenderer`
   (the only renderer) turns that into JSON bytes. HTTP 200.

## 3. Key concepts

- **Serializers.** `ModelSerializer` reads field types from the model, so you mostly list `fields`. Nesting a
  serializer as a field embeds the related object. `SlugRelatedField` shows one field of it (`"city": "pune"`).
- **ViewSets and routers.** `ReadOnlyModelViewSet` = `list` + `retrieve`. `GenericViewSet` + `ListModelMixin` =
  `list` only (our cities and showtimes, as in the contract). The router creates the URLs, and anything else is 405.
- **`get_queryset()` vs `queryset =`.** The class attribute is evaluated once at import. Anything that depends on
  the request or the current time (`timezone.now()`, `request.user` on Day 8) belongs in `get_queryset()`.
- **django-filter.** A `FilterSet` turns query parameters into validated `.filter()` calls: `CharFilter`,
  `NumberFilter`, `DateFilter`, `ChoiceFilter` (rejects unknown values), and `method=` for custom logic.
- **Lookups across multi-valued relations.** In `Movie.objects.filter(showtimes__a=..., showtimes__b=...)`, one
  `.filter()` call means "the **same** showtime matches a and b". The JOIN can duplicate movies, hence `.distinct()`.
  Negation (`~Q(showtimes__status=...)`) becomes "no related row matches", which is usually *not* what you want.
- **N+1 and `select_related`.** Reading `showtime.theatre.city` in a loop costs one query per row unless the
  queryset JOINs those tables in advance. `django_assert_num_queries` in tests keeps it that way.
- **Stable pagination.** `ORDER BY start_time` alone has ties. Add a unique tie-breaker (`id`), or rows can repeat
  or vanish between pages.
- **OpenAPI and drf-spectacular.** The schema is generated from the views, serializers and filters, so the docs
  can't drift from the code. `spectacular --validate --fail-on-warn` runs in the test suite.
- **Reserved parameter names.** DRF claims `?format=` (renderer choice) unless `URL_FORMAT_OVERRIDE = None`. Check for
  clashes like this whenever an API contract chooses parameter names.

## 4. Common mistakes

1. **`timezone.now()` in a class attribute or a default argument.** It is evaluated once and then frozen. Put it in
   `get_queryset()` or call it inside the function.
2. **Testing N+1 with a single row.** One row with N+1 is still just 2 queries. Query-count tests need several rows
   pointing at **different** related objects.
3. **Ordering by a non-unique column with pagination.** It works on your laptop with 10 rows, then users see
   duplicates on page 2 in production.

## 5. Quiz

1. `/api/theatres/` returns 30 theatres, each with a nested city. Without `select_related("city")`, how many
   queries would page 1 run, and why?
2. Why is `?city=` on movies written as one `.filter(a, b, c)` call rather than `.filter(a).filter(b).filter(c)`?
3. What did `?format=IMAX_2D` return before `URL_FORMAT_OVERRIDE = None`, and why?
4. Why is `price` sent as `"250.00"` (a string) instead of `250.0`?
5. A show starts at 00:30 IST on 21 December. Which `?date=` finds it, and what makes that work?

## 6. Own-it review

Today's Own-it task: add the `?language=` filter to `/api/showtimes/`, with a test. Ask for a review when done.

---

## Answers

1. 22: one COUNT, one SELECT for the 20 theatres, and then one query per theatre to load its city (20). With
   `select_related` it's 2.
2. On a multi-valued relation (`showtimes`), separate `.filter()` calls can each be satisfied by a **different**
   showtime. A past show in Pune plus a future show in Mumbai would wrongly count as "showing in Pune".
3. 404. DRF used `?format=` to pick a renderer, found none called `IMAX_2D`, and returned "Not Found" before the
   filter ever ran.
4. JSON numbers are usually parsed as floating point, which can't represent most decimal fractions exactly. A string
   keeps the exact value, and clients convert it to their own decimal type.
5. `?date=2026-12-21`. The `__date` lookup converts `start_time` to the current time zone (Asia/Kolkata, because
   `USE_TZ = True` and `TIME_ZONE = "Asia/Kolkata"`) before taking the date, even though PostgreSQL stores
   19:00 UTC on 20 December.

---

Suggested commit for Day 2:

```
Day 2: catalogue API (DRF, django-filter, OpenAPI docs) with tests
```

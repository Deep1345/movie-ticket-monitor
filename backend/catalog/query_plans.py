"""Helpers for looking at PostgreSQL query plans (D05.S3).

A *query plan* is PostgreSQL's recipe for running a query: which tables to read, with or without
an index, how to join them, whether to sort. `EXPLAIN` shows the recipe; `EXPLAIN ANALYZE` also
runs the query and adds what really happened (time taken, rows produced at each step).

Use these from the `explain_query` command, or by hand in `python manage.py shell`:

    from catalog.query_plans import explain, showtime_list_queryset
    print(explain(showtime_list_queryset(movie=2)))
"""

from contextlib import contextmanager

from django.db import connection, transaction

from catalog.filters import ShowtimeFilter
from catalog.models import Showtime
from catalog.views import ShowtimeViewSet

# The indexes added on Day 1 (see Showtime.Meta.indexes): (movie_id, start_time) and
# (theatre_id, start_time). Read from the model, so this list can't drift from the code.
DAY1_INDEXES = [index.name for index in Showtime._meta.indexes]


def showtime_list_queryset(page_size=20, **filters):
    """The exact query behind GET /api/showtimes/?<filters>, first page only.

    Built from the same pieces the API uses: the viewset's queryset (upcoming shows,
    select_related, ordering) and ShowtimeFilter (city, movie, theatre, date, format). The
    [:page_size] slice adds the LIMIT that pagination adds.
    """
    base = ShowtimeViewSet().get_queryset()
    filterset = ShowtimeFilter(data=filters, queryset=base)
    if not filterset.is_valid():
        raise ValueError(f"Invalid filters: {dict(filterset.errors)}")
    return filterset.qs[:page_size]


def explain(queryset, analyze=True):
    """Return PostgreSQL's plan for a queryset, as text.

    analyze=True runs EXPLAIN (ANALYZE, BUFFERS): the query really executes, and each step shows
    actual time and rows, plus "Buffers: shared hit=N" = how many 8 kB pages it touched (a good
    measure of work done, steadier than milliseconds).
    analyze=False runs plain EXPLAIN: estimates only, nothing executes.

    Careful: ANALYZE really runs the query. Harmless for a SELECT, but never use it on a write
    (UPDATE/DELETE) you don't want to happen, unless inside a transaction you roll back.
    """
    if analyze:
        return queryset.explain(analyze=True, buffers=True)
    return queryset.explain()


def showtime_index_names():
    """Names of all indexes that exist on the showtime table right now, asked from PostgreSQL."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT indexname FROM pg_indexes WHERE tablename = %s ORDER BY indexname",
            [Showtime._meta.db_table],
        )
        return [row[0] for row in cursor.fetchall()]


@contextmanager
def indexes_dropped(names):
    """Temporarily drop indexes: dropped inside the `with` block, back when the block ends.

    This works because in PostgreSQL even schema changes like DROP INDEX are transactional. We
    drop the indexes inside a transaction and then roll it back, which undoes the drop. Nothing
    is changed permanently, even if the code inside the block raises an error.

    (While the transaction is open, other connections that need this table wait, so only do this
    on a development database.)
    """
    existing = set(showtime_index_names())
    unknown = [name for name in names if name not in existing]
    if unknown:
        raise ValueError(f"No such index on {Showtime._meta.db_table}: {', '.join(unknown)}")

    with transaction.atomic():
        with connection.cursor() as cursor:
            for name in names:
                # Index names can't be passed as query parameters, so quote them safely instead.
                cursor.execute(f"DROP INDEX {connection.ops.quote_name(name)}")
        try:
            yield
        finally:
            # Mark the transaction to be rolled back instead of committed when `atomic` exits.
            transaction.set_rollback(True)

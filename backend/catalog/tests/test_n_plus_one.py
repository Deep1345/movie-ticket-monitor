"""The N+1 query problem, shown on purpose, and then fixed.

ShowtimeSerializer prints each showtime's movie, theatre and the theatre's city. Those live in
other tables. If the queryset doesn't load them up front, Django fetches them lazily, one query
at a time, the first time each row's `showtime.movie` (etc.) is read. That's 1 query for the list
plus N more per related object: "N+1".

    naive:  Showtime.objects.all()                                   -> 1 + 3N queries
    fixed:  Showtime.objects.select_related("movie", "theatre__city") -> 1 query

select_related turns the lookups into SQL JOINs, so all four tables come back in one query.
Run with -s to see the printed counts:  pytest catalog/tests/test_n_plus_one.py -s
"""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from catalog.models import City, Movie, Showtime, Theatre
from catalog.serializers import ShowtimeSerializer
from catalog.views import ShowtimeViewSet

pytestmark = pytest.mark.django_db


def create_showtimes(count):
    """`count` showtimes, each with its own movie and theatre (and the theatre's own city).

    Every row points at *different* related objects, the realistic case. (Even with shared
    objects, Django would still query again per row: each Showtime instance loads its own copy.)
    """
    for index in range(count):
        city = City.objects.create(
            source="test", external_id=f"c{index}", name=f"City {index}", slug=f"city-{index}"
        )
        theatre = Theatre.objects.create(
            source="test", external_id=f"t{index}", city=city, name=f"T{index}", area="Centre"
        )
        movie = Movie.objects.create(
            source="test",
            external_id=f"m{index}",
            title=f"Movie {index}",
            language="Hindi",
            certificate="U",
            runtime_minutes=120,
            release_date=timezone.localdate(),
        )
        Showtime.objects.create(
            source="test",
            external_id=f"s{index}",
            movie=movie,
            theatre=theatre,
            start_time=timezone.now() + timedelta(days=1),
            language="Hindi",
            price=Decimal("200"),
            seats_left=50,
        )


def api_queryset():
    """A fresh copy of the queryset the API really uses.

    Always call .all() on a class-level queryset. A QuerySet caches its rows the first time it is
    evaluated, and ShowtimeViewSet.queryset is ONE object shared by everyone. Without .all(), the
    second use would get the first use's cached rows from memory: zero queries, stale data.
    DRF's GenericAPIView.get_queryset() calls .all() for exactly this reason.
    """
    return ShowtimeViewSet.queryset.all()


def count_queries_to_serialize(queryset):
    """Serialize every row, the way the API does, and return how many SQL queries that took."""
    with CaptureQueriesContext(connection) as captured:
        # .data is where the serializer actually reads each row's fields (and related objects).
        ShowtimeSerializer(queryset, many=True).data  # noqa: B018 (evaluated for its queries)
    return len(captured)


@pytest.mark.parametrize("rows", [5, 10])
def test_naive_queryset_has_the_n_plus_one_problem(rows):
    """Without select_related: 1 query for the list + 3 per row (movie, theatre, city)."""
    create_showtimes(rows)

    queries = count_queries_to_serialize(Showtime.objects.all())

    print(f"\nnaive, {rows} rows: {queries} queries")
    assert queries == 1 + 3 * rows  # 16 for 5 rows, 31 for 10: it grows with the data


@pytest.mark.parametrize("rows", [5, 10])
def test_select_related_fixes_it(rows):
    """The API's real queryset: one query, however many rows."""
    create_showtimes(rows)

    queries = count_queries_to_serialize(api_queryset())

    print(f"\nselect_related, {rows} rows: {queries} query")
    assert queries == 1


def test_select_related_returns_the_same_data():
    """The fix changes how the data is loaded, never what is returned."""
    create_showtimes(3)

    naive = ShowtimeSerializer(Showtime.objects.order_by("start_time", "id"), many=True).data
    fixed = ShowtimeSerializer(api_queryset(), many=True).data

    assert naive == fixed


def test_the_sql_uses_joins():
    """Look at the actual SQL: select_related adds INNER JOINs to the three related tables."""
    sql = str(ShowtimeViewSet.queryset.query)

    assert sql.count("INNER JOIN") == 3
    for table in ("catalog_movie", "catalog_theatre", "catalog_city"):
        assert table in sql

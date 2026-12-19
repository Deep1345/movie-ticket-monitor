"""Tests for the movie and theatre counts on /api/cities/ (D05.S2), and the ORM ideas behind them.

Three ORM tools appear here, each with a small example:
- annotate() vs aggregate(): a value per row, vs one value for the whole queryset.
- Q objects: conditions you can combine (&, |, ~) and pass to filter() or to Count(filter=...).
- F objects: refer to another column of the same row inside a query, instead of a Python value.
"""

from datetime import timedelta
from decimal import Decimal
from itertools import count

import pytest
from django.db.models import Count, F, Q
from django.utils import timezone

from catalog.models import City, Movie, Showtime, Theatre
from catalog.views import CityViewSet

pytestmark = pytest.mark.django_db

_ids = count(1)


def make_city(slug):
    return City.objects.create(source="test", external_id=slug, name=slug.title(), slug=slug)


def make_theatre(city):
    n = next(_ids)
    return Theatre.objects.create(
        source="test", external_id=f"t{n}", city=city, name=f"T{n}", area="X"
    )


def make_movie(language="Hindi"):
    n = next(_ids)
    return Movie.objects.create(
        source="test",
        external_id=f"m{n}",
        title=f"Movie {n}",
        language=language,
        certificate="U",
        runtime_minutes=120,
        release_date=timezone.localdate(),
    )


def make_show(movie, theatre, hours_from_now=24, status=Showtime.Status.AVAILABLE, language=None):
    return Showtime.objects.create(
        source="test",
        external_id=f"s{next(_ids)}",
        movie=movie,
        theatre=theatre,
        start_time=timezone.now() + timedelta(hours=hours_from_now),
        language=language or movie.language,
        price=Decimal("200"),
        seats_left=50,
        status=status,
    )


def counts_by_slug(api_client):
    """{slug: (movie_count, theatre_count)} from the real API response."""
    rows = api_client.get("/api/cities/").json()["results"]
    return {row["slug"]: (row["movie_count"], row["theatre_count"]) for row in rows}


@pytest.fixture
def pune():
    """Pune: 3 theatres and 4 upcoming shows of 2 movies.

    Movie A has 3 shows across the first two theatres, movie B 1 show; the third theatre has none.
    """
    city = make_city("pune")
    first, second = make_theatre(city), make_theatre(city)
    make_theatre(city)  # a third theatre with no shows still counts as a theatre
    movie_a, movie_b = make_movie(), make_movie()
    make_show(movie_a, first)
    make_show(movie_a, first, hours_from_now=30)
    make_show(movie_a, second)
    make_show(movie_b, second)
    return city


# --- The API -------------------------------------------------------------------------------------


def test_cities_have_movie_and_theatre_counts(api_client, pune):
    make_city("goa")  # no theatres at all

    assert counts_by_slug(api_client) == {"pune": (2, 3), "goa": (0, 0)}


def test_movie_count_ignores_past_and_cancelled_shows(api_client):
    city = make_city("pune")
    theatre = make_theatre(city)
    make_show(make_movie(), theatre, hours_from_now=-2)  # already started
    make_show(make_movie(), theatre, status=Showtime.Status.CANCELLED)
    make_show(make_movie(), theatre, status=Showtime.Status.SOLD_OUT)  # still counts

    assert counts_by_slug(api_client) == {"pune": (1, 1)}


def test_movie_count_matches_the_movies_city_filter(api_client, pune):
    """The count on the city card must equal the number of movies the city page lists."""
    listed = api_client.get("/api/movies/", {"city": "pune"}).json()["count"]

    assert counts_by_slug(api_client)["pune"][0] == listed


def test_cities_list_still_runs_two_queries(api_client, pune, django_assert_num_queries):
    """The counts are computed inside the same SELECT (GROUP BY), not one query per city."""
    make_city("goa")
    make_city("delhi")

    with django_assert_num_queries(2):  # COUNT(*) for pagination + the SELECT with counts
        api_client.get("/api/cities/")


def test_cities_are_still_sorted_by_name(api_client):
    """annotate() switches off Meta.ordering, so the view orders by name explicitly."""
    for slug in ["mumbai", "bengaluru", "kolkata", "chennai"]:
        make_theatre(make_city(slug))

    slugs = [row["slug"] for row in api_client.get("/api/cities/").json()["results"]]

    assert slugs == ["bengaluru", "chennai", "kolkata", "mumbai"]


# --- Why distinct=True matters -------------------------------------------------------------------


def test_without_distinct_the_joins_inflate_the_counts(pune):
    """Both counts JOIN city -> theatres -> showtimes, so a city row repeats once per showtime.

    Pune has 3 theatres and 4 shows. Without distinct, Count("theatres") counts the joined rows
    (one per show, plus one for the theatre with no shows) instead of the theatres.
    """
    wrong = City.objects.annotate(
        movie_count=Count("theatres__showtimes__movie"),
        theatre_count=Count("theatres"),
    ).get(slug="pune")
    right = CityViewSet().get_queryset().get(slug="pune")

    assert (wrong.movie_count, wrong.theatre_count) == (4, 5)  # inflated by the JOIN
    assert (right.movie_count, right.theatre_count) == (2, 3)  # what we actually want


# --- annotate() vs aggregate() -------------------------------------------------------------------


def test_annotate_gives_a_value_per_row_aggregate_gives_one_value(pune):
    make_theatre(make_city("goa"))

    # annotate(): still a queryset of City objects, each with an extra attribute.
    per_city = City.objects.annotate(theatres_here=Count("theatres")).order_by("slug")
    assert [(city.slug, city.theatres_here) for city in per_city] == [("goa", 1), ("pune", 3)]

    # aggregate(): ends the queryset and returns a plain dict with one value for ALL rows.
    totals = City.objects.aggregate(all_theatres=Count("theatres"))
    assert totals == {"all_theatres": 4}


# --- Q objects -----------------------------------------------------------------------------------


def test_q_objects_combine_conditions(pune):
    """Q lets you write OR (|) and NOT (~), which plain keyword arguments to filter() can't."""
    theatre = Theatre.objects.filter(city=pune).first()
    make_show(make_movie(), theatre, status=Showtime.Status.SOLD_OUT)
    make_show(make_movie(), theatre, status=Showtime.Status.CANCELLED)

    hard_to_get = Showtime.objects.filter(
        Q(status=Showtime.Status.SOLD_OUT) | Q(status=Showtime.Status.FILLING_FAST)
    )
    not_cancelled = Showtime.objects.filter(~Q(status=Showtime.Status.CANCELLED))

    assert hard_to_get.count() == 1
    assert not_cancelled.count() == 5


# --- F objects -----------------------------------------------------------------------------------


def test_f_objects_compare_two_columns(pune):
    """F("movie__language") means "this row's movie's language", evaluated inside SQL.

    Dubbed shows are showtimes whose language differs from their movie's original language.
    Without F, we'd have to load every row into Python and compare there.
    """
    theatre = Theatre.objects.filter(city=pune).first()
    tamil_movie = make_movie(language="Tamil")
    make_show(tamil_movie, theatre, language="Hindi")  # dubbed
    make_show(tamil_movie, theatre, language="Tamil")  # original

    dubbed = Showtime.objects.exclude(language=F("movie__language"))

    assert dubbed.count() == 1
    assert dubbed.get().language == "Hindi"

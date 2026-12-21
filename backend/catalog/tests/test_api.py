"""Tests for the public catalogue API: /api/cities/, /api/movies/, /api/theatres/, /api/showtimes/.

Each list endpoint has a query-count test using pytest-django's `django_assert_num_queries`.
It fails if a list ever starts running one extra query per row (the "N+1" problem).

Showtimes here are created relative to *now* (e.g. "tomorrow at 19:45"), because the API hides
shows that have already started. Fixed dates would silently turn into "the past" one day.
"""

from datetime import datetime, time, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from catalog.models import Showtime
from catalog.tests.factories import CityFactory, MovieFactory, ShowtimeFactory, TheatreFactory

pytestmark = pytest.mark.django_db

# Every list endpoint should run exactly this many queries, however many rows it returns:
# one COUNT(*) for the pagination "count", and one SELECT for the page itself.
LIST_QUERIES = 2

# --- Small helpers -----------------------------------------------------------------------------
# Test data comes from factory_boy factories (catalog/tests/factories.py).


def in_days(days, at):
    """An aware datetime `days` from today, at local (Indian) time `at`."""
    day = timezone.localdate() + timedelta(days=days)
    return datetime.combine(day, at, tzinfo=timezone.get_current_timezone())


def titles(response):
    return [movie["title"] for movie in response.json()["results"]]


def result_ids(response):
    return [row["id"] for row in response.json()["results"]]


# --- Cities --------------------------------------------------------------------------------------


def test_cities_list(api_client):
    CityFactory(name="Mumbai")
    CityFactory(name="Bengaluru")

    response = api_client.get("/api/cities/")

    assert response.status_code == 200
    body = response.json()
    # The pagination envelope: total count, links, and the rows themselves.
    assert set(body) == {"count", "next", "previous", "results"}
    assert body["count"] == 2
    # Ordered by name (City.Meta.ordering).
    assert body["results"][0] == {
        "id": body["results"][0]["id"],
        "name": "Bengaluru",
        "slug": "bengaluru",
        "movie_count": 0,
        "theatre_count": 0,
    }
    assert body["results"][1]["slug"] == "mumbai"


def test_cities_list_query_count(api_client, django_assert_num_queries):
    for index in range(5):
        CityFactory(name=f"City {index}", slug=f"city-{index}")

    with django_assert_num_queries(LIST_QUERIES):
        api_client.get("/api/cities/")


def test_lists_are_paginated_by_20(api_client):
    for index in range(25):
        CityFactory(name=f"City {index:02d}", slug=f"city-{index:02d}")

    first_page = api_client.get("/api/cities/").json()
    second_page = api_client.get(first_page["next"]).json()

    assert first_page["count"] == 25
    assert len(first_page["results"]) == 20
    assert len(second_page["results"]) == 5
    assert second_page["next"] is None


def test_city_detail_is_not_in_the_contract(api_client):
    city = CityFactory()
    assert api_client.get(f"/api/cities/{city.id}/").status_code == 404


# --- Movies --------------------------------------------------------------------------------------


def test_movies_list_fields(api_client):
    MovieFactory(title="The Monsoon Letter", language="Hindi")

    response = api_client.get("/api/movies/")

    assert response.status_code == 200
    movie = response.json()["results"][0]
    assert set(movie) == {
        "id",
        "title",
        "language",
        "certificate",
        "runtime_minutes",
        "release_date",
        "poster_url",
    }


def test_movie_poster_url_is_blank_when_there_is_no_poster(api_client):
    MovieFactory(poster_url="")
    MovieFactory(title="Has Poster", poster_url="https://image.tmdb.org/t/p/w342/abc.jpg")

    rows = {m["title"]: m for m in api_client.get("/api/movies/").json()["results"]}

    assert rows["Has Poster"]["poster_url"] == "https://image.tmdb.org/t/p/w342/abc.jpg"
    assert [m["poster_url"] for t, m in rows.items() if t != "Has Poster"] == [""]


def test_movies_list_query_count(api_client, django_assert_num_queries):
    for index in range(5):
        MovieFactory(title=f"Movie {index}")

    with django_assert_num_queries(LIST_QUERIES):
        api_client.get("/api/movies/")


def test_movie_detail(api_client):
    movie = MovieFactory(title="Red Earth", language="Telugu")

    response = api_client.get(f"/api/movies/{movie.id}/")

    assert response.status_code == 200
    assert response.json()["title"] == "Red Earth"


def test_movie_detail_unknown_id_returns_404(api_client):
    assert api_client.get("/api/movies/999999/").status_code == 404


def test_movies_search_by_title(api_client):
    MovieFactory(title="Kaveri Nights")
    MovieFactory(title="Midnight in Old Delhi")
    MovieFactory(title="Red Earth")

    response = api_client.get("/api/movies/", {"search": "NIGHT"})

    assert titles(response) == ["Kaveri Nights", "Midnight in Old Delhi"]


def test_movies_filter_by_language_ignores_case(api_client):
    MovieFactory(title="The Monsoon Letter", language="Hindi")
    MovieFactory(title="Red Earth", language="Telugu")

    response = api_client.get("/api/movies/", {"language": "hindi"})

    assert titles(response) == ["The Monsoon Letter"]


class TestMoviesShowingInCity:
    """?city=<slug> on /api/movies/: movies with an upcoming, non-cancelled show in that city."""

    @pytest.fixture
    def place(self):
        """A theatre in Pune and one in Mumbai, in a dict: place["pune"], place["mumbai"]."""
        pune, mumbai = CityFactory(name="Pune"), CityFactory(name="Mumbai")
        return {"pune": TheatreFactory(city=pune), "mumbai": TheatreFactory(city=mumbai)}

    def get_titles(self, api_client, city="pune"):
        return titles(api_client.get("/api/movies/", {"city": city}))

    def test_upcoming_show_in_city_counts(self, api_client, place):
        ShowtimeFactory(movie=MovieFactory(title="Here"), theatre=place["pune"])
        ShowtimeFactory(movie=MovieFactory(title="Elsewhere"), theatre=place["mumbai"])

        assert self.get_titles(api_client) == ["Here"]

    def test_past_show_does_not_count(self, api_client, place):
        ShowtimeFactory(
            movie=MovieFactory(title="Old"),
            theatre=place["pune"],
            start_time=timezone.now() - timedelta(hours=1),
        )

        assert self.get_titles(api_client) == []

    def test_cancelled_show_does_not_count(self, api_client, place):
        ShowtimeFactory(
            movie=MovieFactory(title="Cancelled"),
            theatre=place["pune"],
            status=Showtime.Status.CANCELLED,
        )

        assert self.get_titles(api_client) == []

    def test_sold_out_show_counts(self, api_client, place):
        ShowtimeFactory(
            movie=MovieFactory(title="Sold Out"),
            theatre=place["pune"],
            status=Showtime.Status.SOLD_OUT,
            seats_left=0,
        )

        assert self.get_titles(api_client) == ["Sold Out"]

    def test_one_cancelled_show_does_not_hide_the_movie(self, api_client, place):
        """Regression test: ~Q(showtimes__status="cancelled") would wrongly hide this movie."""
        movie = MovieFactory(title="Mixed")
        ShowtimeFactory(movie=movie, theatre=place["pune"], status=Showtime.Status.CANCELLED)
        ShowtimeFactory(
            movie=movie, theatre=place["pune"], status=Showtime.Status.SOLD_OUT, seats_left=0
        )

        assert self.get_titles(api_client) == ["Mixed"]

    def test_conditions_apply_to_the_same_showtime(self, api_client, place):
        """A past show in Pune plus a future show in Mumbai must NOT count as 'showing in Pune'."""
        movie = MovieFactory(title="Split")
        ShowtimeFactory(
            movie=movie, theatre=place["pune"], start_time=timezone.now() - timedelta(hours=1)
        )
        ShowtimeFactory(movie=movie, theatre=place["mumbai"])

        assert self.get_titles(api_client) == []

    def test_movie_with_many_shows_is_listed_once(self, api_client, place):
        movie = MovieFactory(title="Popular")
        for hour in (10, 13, 16, 19):
            ShowtimeFactory(
                movie=movie, theatre=place["pune"], start_time=in_days(1, time(hour, 0))
            )

        assert self.get_titles(api_client) == ["Popular"]

    def test_unknown_city_returns_empty_list(self, api_client, place):
        ShowtimeFactory(theatre=place["pune"])

        assert self.get_titles(api_client, city="atlantis") == []

    def test_query_count(self, api_client, place, django_assert_num_queries):
        for index in range(5):
            ShowtimeFactory(movie=MovieFactory(title=f"Movie {index}"), theatre=place["pune"])

        with django_assert_num_queries(LIST_QUERIES):
            api_client.get("/api/movies/", {"city": "pune"})


# --- Theatres ------------------------------------------------------------------------------------


def test_theatres_list_nests_the_city(api_client):
    TheatreFactory(city=CityFactory(name="Chennai"), name="Moonlight")

    response = api_client.get("/api/theatres/")

    assert response.status_code == 200
    theatre = response.json()["results"][0]
    assert theatre["name"] == "Moonlight"
    assert theatre["city"] == {"id": theatre["city"]["id"], "name": "Chennai", "slug": "chennai"}


def test_theatre_location_is_numbers_or_null(api_client):
    """Coordinates are JSON numbers (not strings like prices), and null when unknown."""
    TheatreFactory(name="Mapped", latitude=13.05634, longitude=80.25869)
    TheatreFactory(name="Unmapped")

    rows = {t["name"]: t for t in api_client.get("/api/theatres/").json()["results"]}

    assert (rows["Mapped"]["latitude"], rows["Mapped"]["longitude"]) == (13.05634, 80.25869)
    assert (rows["Unmapped"]["latitude"], rows["Unmapped"]["longitude"]) == (None, None)


def test_theatres_list_query_count(api_client, django_assert_num_queries):
    """Theatres from several cities: the nested city must not add a query per row."""
    for city_name in ("Pune", "Mumbai", "Delhi"):
        city = CityFactory(name=city_name)
        TheatreFactory(city=city, name=f"{city_name} One")
        TheatreFactory(city=city, name=f"{city_name} Two")

    with django_assert_num_queries(LIST_QUERIES):
        api_client.get("/api/theatres/")


def test_theatres_filter_by_city(api_client):
    TheatreFactory(city=CityFactory(name="Pune"), name="In Pune")
    TheatreFactory(city=CityFactory(name="Mumbai"), name="In Mumbai")

    response = api_client.get("/api/theatres/", {"city": "pune"})

    assert [theatre["name"] for theatre in response.json()["results"]] == ["In Pune"]


def test_theatre_detail_and_404(api_client):
    theatre = TheatreFactory(name="Aurora")  # the factory also creates its city

    assert api_client.get(f"/api/theatres/{theatre.id}/").json()["name"] == "Aurora"
    assert api_client.get("/api/theatres/999999/").status_code == 404


# --- Showtimes -----------------------------------------------------------------------------------


@pytest.fixture
def pune_theatre():
    return TheatreFactory(city=CityFactory(name="Pune"), name="Aurora Pune")


def test_showtime_response_shape(api_client, pune_theatre):
    movie = MovieFactory(title="Kaveri Nights")
    ShowtimeFactory(
        movie=movie,
        theatre=pune_theatre,
        start_time=in_days(1, time(19, 45)),
        price=Decimal("250.50"),
    )

    row = api_client.get("/api/showtimes/").json()["results"][0]

    assert row["start_time"].endswith("T19:45:00+05:30")  # shown in Indian time
    assert row["price"] == "250.50"  # exact decimal, sent as a string
    assert row["status"] == "available"
    assert row["movie"] == {
        "id": movie.id,
        "title": "Kaveri Nights",
        "certificate": "UA",
        "runtime_minutes": 150,
        "poster_url": "",
    }
    assert row["theatre"] == {
        "id": pune_theatre.id,
        "name": "Aurora Pune",
        "area": "Centre",
        "city": "pune",
    }


def test_showtimes_list_query_count(api_client, django_assert_num_queries):
    """Showtimes across several movies, theatres and cities: still a fixed number of queries."""
    for city_name in ("Pune", "Mumbai"):
        theatre = TheatreFactory(city=CityFactory(name=city_name))
        for index in range(3):
            ShowtimeFactory(movie=MovieFactory(title=f"{city_name} {index}"), theatre=theatre)

    with django_assert_num_queries(LIST_QUERIES):
        response = api_client.get("/api/showtimes/")
    assert response.json()["count"] == 6


def test_past_showtimes_are_hidden(api_client, pune_theatre):
    movie = MovieFactory()
    past = ShowtimeFactory(
        movie=movie, theatre=pune_theatre, start_time=timezone.now() - timedelta(minutes=1)
    )
    upcoming = ShowtimeFactory(
        movie=movie, theatre=pune_theatre, start_time=timezone.now() + timedelta(minutes=5)
    )

    ids = result_ids(api_client.get("/api/showtimes/"))

    assert upcoming.id in ids
    assert past.id not in ids


def test_cancelled_upcoming_showtimes_are_listed(api_client, pune_theatre):
    show = ShowtimeFactory(theatre=pune_theatre, status=Showtime.Status.CANCELLED)

    rows = api_client.get("/api/showtimes/").json()["results"]

    assert [(row["id"], row["status"]) for row in rows] == [(show.id, "cancelled")]


def test_showtimes_filter_by_city(api_client, pune_theatre):
    movie = MovieFactory()
    in_pune = ShowtimeFactory(movie=movie, theatre=pune_theatre)
    ShowtimeFactory(movie=movie, theatre=TheatreFactory(city=CityFactory(name="Mumbai")))

    assert result_ids(api_client.get("/api/showtimes/", {"city": "pune"})) == [in_pune.id]


def test_showtimes_filter_by_movie_and_theatre(api_client, pune_theatre):
    wanted_movie, other_movie = MovieFactory(title="Wanted"), MovieFactory(title="Other")
    other_theatre = TheatreFactory(city=pune_theatre.city, name="Other")
    wanted = ShowtimeFactory(movie=wanted_movie, theatre=pune_theatre)
    ShowtimeFactory(movie=other_movie, theatre=pune_theatre)
    ShowtimeFactory(movie=wanted_movie, theatre=other_theatre)

    response = api_client.get(
        "/api/showtimes/", {"movie": wanted_movie.id, "theatre": pune_theatre.id}
    )

    assert result_ids(response) == [wanted.id]


def test_showtimes_filter_by_format(api_client, pune_theatre):
    movie = MovieFactory()
    imax = ShowtimeFactory(movie=movie, theatre=pune_theatre, format=Showtime.Format.IMAX_2D)
    ShowtimeFactory(movie=movie, theatre=pune_theatre, format=Showtime.Format.TWO_D)

    assert result_ids(api_client.get("/api/showtimes/", {"format": "IMAX_2D"})) == [imax.id]


def test_showtimes_filter_by_language_includes_dubbed_shows(api_client, pune_theatre):
    """?language= matches the screening's language, so a dubbed show counts."""
    english_film = MovieFactory(title="Avengers", language="English")
    tamil_film = MovieFactory(title="Jailer", language="Tamil")
    dubbed = ShowtimeFactory(movie=english_film, theatre=pune_theatre, language="Tamil")
    original = ShowtimeFactory(movie=tamil_film, theatre=pune_theatre, language="Tamil")
    ShowtimeFactory(movie=english_film, theatre=pune_theatre, language="English")

    response = api_client.get("/api/showtimes/", {"language": "Tamil"})

    assert sorted(result_ids(response)) == sorted([dubbed.id, original.id])


def test_showtimes_language_filter_ignores_case(api_client, pune_theatre):
    hindi = ShowtimeFactory(theatre=pune_theatre, language="Hindi")
    ShowtimeFactory(theatre=pune_theatre, language="Telugu")

    assert result_ids(api_client.get("/api/showtimes/", {"language": "hINDi"})) == [hindi.id]


def test_showtimes_unknown_language_gives_an_empty_list(api_client, pune_theatre):
    """Languages are free text, so an unknown one is simply "no matches", not an error."""
    ShowtimeFactory(theatre=pune_theatre, language="Hindi")

    response = api_client.get("/api/showtimes/", {"language": "Klingon"})

    assert response.status_code == 200
    assert result_ids(response) == []


def test_showtimes_invalid_format_returns_400(api_client):
    """Also proves ?format= is our filter, not DRF's response-format switch.

    See URL_FORMAT_OVERRIDE in settings.py.
    """
    response = api_client.get("/api/showtimes/", {"format": "8K"})

    assert response.status_code == 400
    assert "format" in response.json()["error"]["fields"]


def test_showtimes_filter_by_date_uses_indian_time(api_client, pune_theatre):
    """00:30 IST is still the previous day in UTC. ?date= must use the Indian date."""
    late_night = ShowtimeFactory(theatre=pune_theatre, start_time=in_days(2, time(0, 30)))
    indian_date = timezone.localdate() + timedelta(days=2)
    utc_date = indian_date - timedelta(days=1)

    assert result_ids(api_client.get("/api/showtimes/", {"date": indian_date})) == [late_night.id]
    assert result_ids(api_client.get("/api/showtimes/", {"date": utc_date})) == []


def test_showtimes_with_the_same_start_time_have_a_stable_order(api_client, pune_theatre):
    """Ties on start_time are broken by id, so pagination never repeats or skips a row."""
    same_time = in_days(1, time(19, 45))
    shows = [
        ShowtimeFactory(
            movie=MovieFactory(title=f"Movie {i}"), theatre=pune_theatre, start_time=same_time
        )
        for i in range(5)
    ]

    assert result_ids(api_client.get("/api/showtimes/")) == [show.id for show in shows]


# --- Read-only ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url", ["/api/cities/", "/api/movies/", "/api/theatres/", "/api/showtimes/"]
)
def test_catalogue_is_read_only(api_client, url):
    """The catalogue can't be changed through the API: POST is not allowed."""
    assert api_client.post(url, {}).status_code == 405

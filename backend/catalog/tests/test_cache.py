"""Tests for caching the catalogue list endpoints (D09.S3, catalog/cache.py).

The two promises:
- a repeated request is a cache HIT, answered without a single database query;
- a change to the catalogue is visible on the very next request (the version key is bumped).

Tests run with LocMemCache (settings: TESTING), which behaves like Redis for get/set/incr.
"""

from io import StringIO

import pytest
from django.core.cache import cache
from django.core.management import call_command

from catalog.cache import VERSION_KEY, bump_catalog_version, catalogue_version
from catalog.management.commands.seed_data import CITIES
from catalog.models import Movie
from catalog.tests.factories import CityFactory, MovieFactory, ShowtimeFactory, TheatreFactory

pytestmark = pytest.mark.django_db

LIST_URLS = ["/api/cities/", "/api/movies/", "/api/theatres/", "/api/showtimes/"]


def titles(response):
    return [row["title"] for row in response.json()["results"]]


# --- Hits and misses -----------------------------------------------------------------------------


@pytest.mark.parametrize("url", LIST_URLS)
def test_second_identical_request_is_a_hit_with_no_database_queries(
    api_client, showtime, url, django_assert_num_queries
):
    first = api_client.get(url)

    with django_assert_num_queries(0):
        second = api_client.get(url)

    assert (first["X-Cache"], second["X-Cache"]) == ("MISS", "HIT")
    assert second.status_code == 200
    assert second.json() == first.json()


def test_different_filters_are_cached_separately(api_client, showtime):
    all_cities = api_client.get("/api/showtimes/")
    other_city = api_client.get("/api/showtimes/", {"city": "nowhere"})

    assert other_city["X-Cache"] == "MISS"
    assert all_cities.json()["count"] == 1
    assert other_city.json()["count"] == 0


def test_query_parameter_order_does_not_matter(api_client, showtime):
    api_client.get("/api/showtimes/?city=bengaluru&format=2D")

    response = api_client.get("/api/showtimes/?format=2D&city=bengaluru")

    assert response["X-Cache"] == "HIT"


def test_errors_are_not_cached(api_client, db):
    first = api_client.get("/api/showtimes/", {"date": "not-a-date"})
    second = api_client.get("/api/showtimes/", {"date": "not-a-date"})

    assert first.status_code == second.status_code == 400
    # The error comes from the exception handler, before anything is cached or marked.
    assert "X-Cache" not in second


def test_detail_endpoints_are_not_cached(api_client, movie):
    api_client.get(f"/api/movies/{movie.id}/")

    response = api_client.get(f"/api/movies/{movie.id}/")

    assert "X-Cache" not in response


def test_cached_pages_expire_after_the_configured_time(api_client, movie, settings):
    """The TTL comes from CATALOG_CACHE_SECONDS; 0 seconds means 'expire at once'."""
    settings.CATALOG_CACHE_SECONDS = 0
    api_client.get("/api/movies/")

    assert api_client.get("/api/movies/")["X-Cache"] == "MISS"


# --- Changes are visible immediately -------------------------------------------------------------


def test_new_movie_is_visible_on_the_next_request(api_client, movie):
    assert titles(api_client.get("/api/movies/")) == [movie.title]

    MovieFactory(title="A brand new film")
    response = api_client.get("/api/movies/")

    assert response["X-Cache"] == "MISS"
    assert "A brand new film" in titles(response)


def test_edited_and_deleted_rows_are_visible_on_the_next_request(api_client, movie):
    api_client.get("/api/movies/")

    movie.title = "Renamed"
    movie.save()
    assert titles(api_client.get("/api/movies/")) == ["Renamed"]

    movie.delete()
    assert titles(api_client.get("/api/movies/")) == []


def test_a_showtime_change_invalidates_the_city_counts(api_client, theatre):
    """One version for the whole catalogue: a new showtime refreshes /api/cities/ too."""
    assert api_client.get("/api/cities/").json()["results"][0]["movie_count"] == 0

    ShowtimeFactory(theatre=theatre)

    assert api_client.get("/api/cities/").json()["results"][0]["movie_count"] == 1


def test_bulk_changes_need_an_explicit_bump(api_client, movie):
    """queryset.update() skips signals, so the cache can't know... until someone bumps."""
    api_client.get("/api/movies/")

    Movie.objects.update(title="Bulk renamed")
    stale = api_client.get("/api/movies/")
    bump_catalog_version()
    fresh = api_client.get("/api/movies/")

    assert titles(stale) == [movie.title]  # served from the cache: the update went unnoticed
    assert titles(fresh) == ["Bulk renamed"]


def test_seed_data_invalidates_the_cache(api_client, django_capture_on_commit_callbacks):
    """seed_data uses bulk operations, so it bumps the version itself after committing."""
    CityFactory()
    api_client.get("/api/cities/")

    # Tests run inside a transaction that's never committed, so on_commit callbacks wait
    # forever. This fixture collects them and (execute=True) runs them at the end of the block.
    with django_capture_on_commit_callbacks(execute=True):
        call_command("seed_data", "--reset", stdout=StringIO())

    response = api_client.get("/api/cities/")
    assert response["X-Cache"] == "MISS"
    assert response.json()["count"] == len(CITIES) + 1  # the seed's cities + the one above


# --- The version key -----------------------------------------------------------------------------


def test_saving_bumps_the_version_now_and_again_after_commit(django_capture_on_commit_callbacks):
    start = catalogue_version()

    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        TheatreFactory()  # saves a City too: 2 saves
        after_saves = catalogue_version()

    assert after_saves == start + 2  # bumped immediately, once per save
    assert len(callbacks) == 2  # ...and once more per save, after the commit
    assert catalogue_version() == start + 4


def test_version_starts_from_the_clock_so_it_never_repeats_after_a_flush():
    """If Redis is emptied, the new version is a new timestamp, larger than any old one."""
    old = catalogue_version()
    cache.delete(VERSION_KEY)

    assert catalogue_version() >= old


def test_no_caching_when_the_cache_is_unavailable(api_client, movie, monkeypatch):
    """catalogue_version() is None when Redis is down: every request goes to the database."""
    monkeypatch.setattr("catalog.cache.catalogue_version", lambda: None)
    api_client.get("/api/movies/")

    response = api_client.get("/api/movies/")

    assert response.status_code == 200
    assert response["X-Cache"] == "MISS"

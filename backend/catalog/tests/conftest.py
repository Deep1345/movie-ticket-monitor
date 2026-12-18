"""Shared test fixtures for the catalog app.

A pytest *fixture* is a function that prepares something a test needs. A test asks for it simply by
naming it as an argument, for example `def test_x(showtime): ...`. pytest runs the fixture first and
passes in the result. Fixtures can use other fixtures: `showtime` needs a `movie` and a `theatre`.

conftest.py is a special file name: pytest loads it automatically for every test in this folder.

On Day 6 these hand-written fixtures are replaced by factory_boy factories.
"""

from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from rest_framework.test import APIClient

from catalog.models import City, Movie, Showtime, Theatre

IST = ZoneInfo("Asia/Kolkata")


@pytest.fixture
def api_client():
    """DRF's test client. It sends requests to the API without running a real server."""
    return APIClient()


@pytest.fixture
def city(db):
    """One city. The `db` argument is pytest-django's fixture that allows database access."""
    return City.objects.create(
        source="test", external_id="city-1", name="Bengaluru", slug="bengaluru"
    )


@pytest.fixture
def movie(db):
    """One movie."""
    return Movie.objects.create(
        source="test",
        external_id="movie-1",
        title="Kaveri Nights",
        language="Kannada",
        certificate=Movie.Certificate.UA,
        runtime_minutes=151,
        release_date=date(2026, 12, 1),
    )


@pytest.fixture
def theatre(city):
    """One theatre in the `city` fixture."""
    return Theatre.objects.create(
        source="test", external_id="theatre-1", city=city, name="Aurora", area="Indiranagar"
    )


@pytest.fixture
def showtime(movie, theatre):
    """One showtime at 7:45 pm Indian time, with default format and status."""
    return Showtime.objects.create(
        source="test",
        external_id="show-1",
        movie=movie,
        theatre=theatre,
        start_time=datetime(2026, 12, 20, 19, 45, tzinfo=IST),
        language="Kannada",
        price=Decimal("250.50"),
        seats_left=120,
    )

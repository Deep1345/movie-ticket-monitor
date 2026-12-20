"""Shared test fixtures for the catalog app.

A pytest *fixture* is a function that prepares something a test needs. A test asks for it simply by
naming it as an argument, for example `def test_x(showtime): ...`. pytest runs the fixture first and
passes in the result. Fixtures can use other fixtures: `showtime` needs a `movie` and a `theatre`.

conftest.py is a special file name: pytest loads it automatically for every test in this folder.

These fixtures are named, recognisable objects built with the factories in factories.py. For
anything else, call the factories directly in the test.
"""

from decimal import Decimal

import pytest

from catalog.tests.factories import CityFactory, MovieFactory, ShowtimeFactory, TheatreFactory


@pytest.fixture
def city(db):
    """Bengaluru. The `db` argument is pytest-django's fixture that allows database access."""
    return CityFactory(name="Bengaluru")


@pytest.fixture
def movie(db):
    """Kaveri Nights, a Kannada film."""
    return MovieFactory(title="Kaveri Nights", language="Kannada", runtime_minutes=151)


@pytest.fixture
def theatre(city):
    """Aurora, in the `city` fixture (Bengaluru)."""
    return TheatreFactory(city=city, name="Aurora", area="Indiranagar")


@pytest.fixture
def showtime(movie, theatre):
    """Kaveri Nights at Aurora, tomorrow at 7:45 pm Indian time, with default format and status."""
    return ShowtimeFactory(movie=movie, theatre=theatre, price=Decimal("250.50"), seats_left=120)

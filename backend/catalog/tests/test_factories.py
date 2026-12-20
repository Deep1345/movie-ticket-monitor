"""The factories themselves: they must build valid, upcoming, unique objects every time."""

import pytest
from django.utils import timezone

from accounts.tests.factories import DEFAULT_PASSWORD, UserFactory
from catalog.models import Showtime
from catalog.tests.factories import CityFactory, MovieFactory, ShowtimeFactory

pytestmark = pytest.mark.django_db


def test_a_showtime_brings_its_whole_family():
    show = ShowtimeFactory()

    assert show.pk and show.movie.pk and show.theatre.pk and show.theatre.city.pk
    assert show.start_time > timezone.now()  # always upcoming, so the API lists it
    assert show.status == Showtime.Status.AVAILABLE
    assert show.language == show.movie.language


def test_values_are_unique_across_objects():
    first, second = CityFactory(), CityFactory()

    assert first.external_id != second.external_id
    assert first.slug != second.slug


def test_overrides_and_double_underscore_reach_related_objects():
    show = ShowtimeFactory(theatre__city__name="Pune", movie__language="Tamil")

    assert show.theatre.city.slug == "pune"  # slug follows the name
    assert show.language == "Tamil"  # language follows the movie


def test_build_does_not_touch_the_database():
    movie = MovieFactory.build()

    assert movie.pk is None


def test_users_get_a_hashed_password():
    user = UserFactory()

    assert user.password.startswith("pbkdf2_sha256$")
    assert user.check_password(DEFAULT_PASSWORD)

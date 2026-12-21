"""Tests for the catalogue models: database constraints, delete rules, defaults and __str__."""

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from catalog.models import City, Movie, Showtime, Theatre
from catalog.tests.factories import ShowtimeFactory

IST = ZoneInfo("Asia/Kolkata")

# Every test in this file may use the database.
pytestmark = pytest.mark.django_db


def copy_with(instance, **changes):
    """Save a copy of `instance` as a brand-new row, with some fields changed.

    Setting pk (and id) to None makes Django INSERT a new row instead of UPDATE-ing the old one.
    """
    instance.pk = None
    instance.id = None
    for field, value in changes.items():
        setattr(instance, field, value)
    instance.save()
    return instance


# --- The (source, external_id) unique constraint -------------------------------------------------


@pytest.mark.parametrize("fixture_name", ["city", "movie", "theatre", "showtime"])
def test_duplicate_source_and_external_id_is_rejected(request, fixture_name):
    """The database refuses a second row with the same (source, external_id), for every model.

    parametrize runs this test four times, once per model. request.getfixturevalue() loads the
    fixture by name, so one test covers all four models.
    """
    original = request.getfixturevalue(fixture_name)
    extra = {"slug": "another-slug"} if fixture_name == "city" else {}

    # atomic() wraps the failing INSERT in a savepoint. In PostgreSQL, an error aborts the current
    # transaction, so without it the database would refuse any further query in this test.
    with pytest.raises(IntegrityError), transaction.atomic():
        copy_with(original, **extra)  # same source and external_id


@pytest.mark.parametrize("fixture_name", ["city", "movie", "theatre", "showtime"])
def test_same_external_id_from_a_different_source_is_allowed(request, fixture_name):
    """external_id only has to be unique within one source."""
    original = request.getfixturevalue(fixture_name)
    extra = {"slug": "another-slug"} if fixture_name == "city" else {}

    copy_with(original, source="synthetic", **extra)

    model = type(original)
    assert model.objects.filter(external_id=original.external_id).count() == 2


def test_city_slug_must_be_unique(city):
    with pytest.raises(IntegrityError), transaction.atomic():
        copy_with(city, external_id="city-2")  # different ID, same slug


def test_seats_left_cannot_be_negative(showtime):
    """PositiveIntegerField adds a CHECK (seats_left >= 0) constraint in PostgreSQL."""
    showtime.seats_left = -1
    with pytest.raises(IntegrityError), transaction.atomic():
        showtime.save()


# --- Delete rules (on_delete) --------------------------------------------------------------------


def test_city_with_theatres_cannot_be_deleted(theatre):
    """Theatre.city uses PROTECT."""
    with pytest.raises(ProtectedError):
        theatre.city.delete()
    assert City.objects.filter(pk=theatre.city_id).exists()


def test_deleting_a_movie_deletes_its_showtimes(showtime):
    """Showtime.movie uses CASCADE."""
    showtime.movie.delete()
    assert not Showtime.objects.filter(pk=showtime.pk).exists()


def test_deleting_a_theatre_deletes_its_showtimes(showtime):
    """Showtime.theatre uses CASCADE."""
    showtime.theatre.delete()
    assert not Showtime.objects.filter(pk=showtime.pk).exists()


# --- Defaults and stored values ------------------------------------------------------------------


def test_showtime_defaults(showtime):
    assert showtime.status == Showtime.Status.AVAILABLE
    assert showtime.format == Showtime.Format.TWO_D


def test_price_is_stored_exactly(showtime):
    """DecimalField keeps money exact: what we save is exactly what we read back."""
    showtime.refresh_from_db()  # re-read the row from PostgreSQL
    assert showtime.price == Decimal("250.50")


def test_updated_at_changes_on_save(movie):
    """auto_now sets updated_at to the current time on every save."""
    first = movie.updated_at
    movie.title = "Kaveri Nights (Director's Cut)"
    movie.save()
    assert movie.updated_at > first


def test_theatre_needs_both_coordinates_or_neither(theatre):
    """The check constraint refuses half a location."""
    theatre.latitude = 12.97
    with pytest.raises(IntegrityError), transaction.atomic():
        theatre.save()


def test_theatre_coordinates_out_of_range_fail_validation(theatre):
    """Validators run in forms and the admin (full_clean), not on a plain save()."""
    theatre.latitude, theatre.longitude = 120, 77.6
    with pytest.raises(ValidationError) as error:
        theatre.full_clean()
    assert set(error.value.message_dict) == {"latitude"}


# --- __str__ -------------------------------------------------------------------------------------


def test_city_str(city):
    assert str(city) == "Bengaluru"


def test_movie_str(movie):
    assert str(movie) == "Kaveri Nights (Kannada)"


def test_theatre_str(theatre):
    assert str(theatre) == "Aurora, Bengaluru"


def test_showtime_str_uses_indian_time(movie, theatre):
    """The time is stored in UTC (14:15) but __str__ shows Indian time (19:45).

    A fixed date is fine here: this test only formats a time, it doesn't ask the API for
    upcoming shows.
    """
    showtime = ShowtimeFactory(
        movie=movie, theatre=theatre, start_time=datetime(2026, 12, 20, 19, 45, tzinfo=IST)
    )

    showtime.refresh_from_db()  # the value read back from PostgreSQL is in UTC
    assert showtime.start_time.hour == 14
    assert str(showtime) == "Kaveri Nights at Aurora on 2026-12-20 19:45"


def test_every_model_is_registered_in_the_admin():
    """A quick guard that D01.S2's admin registrations stay in place."""
    from django.contrib import admin

    for model in (City, Movie, Theatre, Showtime):
        assert admin.site.is_registered(model)

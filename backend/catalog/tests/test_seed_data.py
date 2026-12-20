"""Tests for the `seed_data` management command."""

from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from catalog.models import City, Movie, Showtime, Theatre
from catalog.tests.factories import CityFactory

pytestmark = pytest.mark.django_db


def run_seed(*args):
    """Run `manage.py seed_data <args>` from Python, hiding its output. Returns the output text."""
    output = StringIO()
    call_command("seed_data", *args, stdout=output)
    return output.getvalue()


def snapshot():
    """Everything the seed created, as plain values, ignoring database IDs and timestamps.

    Database IDs keep counting up after a reset and updated_at is "now", so those always differ.
    If two snapshots are equal, the two runs created the same data.
    """
    return {
        "cities": list(
            City.objects.order_by("external_id").values_list("external_id", "name", "slug")
        ),
        "movies": list(
            Movie.objects.order_by("external_id").values_list(
                "external_id", "title", "language", "certificate", "runtime_minutes", "release_date"
            )
        ),
        "theatres": list(
            Theatre.objects.order_by("external_id").values_list(
                "external_id", "name", "area", "city__slug"
            )
        ),
        "showtimes": list(
            Showtime.objects.order_by("external_id").values_list(
                "external_id",
                "movie__external_id",
                "theatre__external_id",
                "start_time",
                "format",
                "language",
                "price",
                "status",
                "seats_left",
            )
        ),
    }


def test_seed_creates_the_expected_amount_of_data():
    output = run_seed("--seed", "42")

    assert City.objects.count() == 5
    assert Movie.objects.count() == 12
    assert Theatre.objects.count() == 30
    # 30 theatres x 4 movies x 7 days x 2 shows per day
    assert Showtime.objects.count() == 1680
    assert not Showtime.objects.exclude(source="seed").exists()
    assert "Seeded 5 cities" in output


def test_same_seed_gives_the_same_data():
    run_seed("--seed", "42")
    first = snapshot()

    run_seed("--reset", "--seed", "42")

    assert snapshot() == first


def test_different_seed_gives_different_data():
    run_seed("--seed", "42")
    first = snapshot()

    run_seed("--reset", "--seed", "7")

    assert snapshot()["showtimes"] != first["showtimes"]


def test_running_twice_without_reset_fails_clearly():
    run_seed()
    with pytest.raises(CommandError, match="--reset"):
        run_seed()
    # The failed run created nothing extra.
    assert City.objects.count() == 5


def test_reset_keeps_rows_from_other_sources():
    """--reset only deletes source="seed" rows. Data typed into the admin survives."""
    run_seed()
    manual_city = CityFactory(source="manual", name="Pune")

    run_seed("--reset")

    assert City.objects.filter(pk=manual_city.pk).exists()
    assert City.objects.filter(source="seed").count() == 5

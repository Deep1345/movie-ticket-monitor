"""Tests for SubscriptionSerializer's validation (D08.S2), without going through the API.

The API tests (test_api.py, D08.S4) then check the same rules arrive as proper error responses.
"""

from datetime import date

import pytest

from catalog.tests.factories import CityFactory, MovieFactory, TheatreFactory
from watchlists.serializers import SubscriptionSerializer
from watchlists.tests.factories import SubscriptionFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def chennai():
    return CityFactory(name="Chennai")


def errors_for(data, instance=None, partial=False):
    """Run the serializer on `data` and return its errors ({} when valid)."""
    serializer = SubscriptionSerializer(instance=instance, data=data, partial=partial)
    serializer.is_valid()
    return serializer.errors


# --- Valid input ---------------------------------------------------------------------------------


def test_only_a_city_is_required(chennai):
    serializer = SubscriptionSerializer(data={"city": chennai.id})

    assert serializer.is_valid(), serializer.errors
    assert serializer.validated_data == {"city": chennai}


def test_a_fully_specified_watchlist_is_valid(chennai):
    data = {
        "city": chennai.id,
        "movie": MovieFactory().id,
        "theatre": TheatreFactory(city=chennai).id,
        "format": "IMAX_2D",
        "date_from": "2026-12-24",
        "date_to": "2026-12-26",
        "event_types": ["seats_available", "sold_out"],
        "is_active": False,
    }

    assert errors_for(data) == {}


def test_same_start_and_end_date_is_valid(chennai):
    assert (
        errors_for({"city": chennai.id, "date_from": "2026-12-25", "date_to": "2026-12-25"}) == {}
    )


def test_duplicate_event_types_are_removed_keeping_the_order(chennai):
    serializer = SubscriptionSerializer(
        data={"city": chennai.id, "event_types": ["sold_out", "new_showtime", "sold_out"]}
    )

    assert serializer.is_valid()
    assert serializer.validated_data["event_types"] == ["sold_out", "new_showtime"]


def test_output_includes_names_for_display(chennai):
    movie = MovieFactory(title="Jailer 2")
    subscription = SubscriptionFactory(city=chennai, movie=movie)

    data = SubscriptionSerializer(subscription).data

    assert data["city_name"] == "Chennai"
    assert data["movie_title"] == "Jailer 2"
    assert data["theatre_name"] is None  # "any theatre"
    assert "user" not in data


# --- Invalid input: each error under the field to fix ---------------------------------------------


def test_city_is_required():
    assert set(errors_for({})) == {"city"}


def test_unknown_ids_are_field_errors(chennai):
    errors = errors_for({"city": 999999, "movie": 999999, "theatre": 999999})

    assert set(errors) == {"city", "movie", "theatre"}


def test_end_date_before_start_date_is_an_error_on_date_to(chennai):
    errors = errors_for({"city": chennai.id, "date_from": "2026-12-26", "date_to": "2026-12-24"})

    assert errors == {"date_to": ["The end date can't be before the start date."]}


def test_theatre_must_be_in_the_chosen_city(chennai):
    mumbai_theatre = TheatreFactory(city=CityFactory(name="Mumbai"), name="PVR Juhu")

    errors = errors_for({"city": chennai.id, "theatre": mumbai_theatre.id})

    assert errors == {"theatre": ["PVR Juhu is not in Chennai. Pick a theatre in that city."]}


def test_both_rules_are_reported_together(chennai):
    data = {
        "city": chennai.id,
        "theatre": TheatreFactory().id,  # in some other city
        "date_from": "2026-12-26",
        "date_to": "2026-12-24",
    }

    assert set(errors_for(data)) == {"theatre", "date_to"}


@pytest.mark.parametrize(
    ("field", "value"),
    [("event_types", ["party"]), ("event_types", "sold_out"), ("format", "8K")],
    ids=["unknown event type", "event_types not a list", "unknown format"],
)
def test_unknown_choices_are_field_errors(chennai, field, value):
    assert set(errors_for({"city": chennai.id, field: value})) == {field}


# --- PATCH: rules use the saved values for fields that weren't sent -------------------------------


def test_patch_date_to_is_checked_against_the_saved_date_from(chennai):
    saved = SubscriptionFactory(city=chennai, date_from=date(2026, 12, 26))

    errors = errors_for({"date_to": "2026-12-24"}, instance=saved, partial=True)

    assert set(errors) == {"date_to"}


def test_patch_city_is_checked_against_the_saved_theatre(chennai):
    saved = SubscriptionFactory(city=chennai, theatre=TheatreFactory(city=chennai))

    errors = errors_for({"city": CityFactory(name="Delhi").id}, instance=saved, partial=True)

    assert set(errors) == {"theatre"}


def test_patch_city_and_theatre_together_is_fine(chennai):
    saved = SubscriptionFactory(city=chennai, theatre=TheatreFactory(city=chennai))
    delhi = CityFactory(name="Delhi")

    data = {"city": delhi.id, "theatre": TheatreFactory(city=delhi).id}

    assert errors_for(data, instance=saved, partial=True) == {}


def test_patch_clearing_the_theatre_is_fine(chennai):
    saved = SubscriptionFactory(city=chennai, theatre=TheatreFactory(city=chennai))

    assert errors_for({"theatre": None}, instance=saved, partial=True) == {}

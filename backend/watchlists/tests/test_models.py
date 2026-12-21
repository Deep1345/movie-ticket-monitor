"""Tests for the Subscription model: defaults, the array field and the database rules."""

from datetime import date

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from accounts.tests.factories import UserFactory
from catalog.tests.factories import CityFactory, MovieFactory, TheatreFactory
from watchlists.models import EventType, Subscription
from watchlists.tests.factories import SubscriptionFactory

pytestmark = pytest.mark.django_db


def test_defaults_mean_any_and_all():
    """A new watchlist with only a city: active, all event types, no other limits."""
    subscription = SubscriptionFactory()

    assert subscription.is_active is True
    assert subscription.event_types == []
    assert subscription.movie is None and subscription.theatre is None
    assert subscription.format == ""
    assert subscription.date_from is None and subscription.date_to is None
    assert subscription.created_at is not None


def test_event_types_are_stored_as_a_postgresql_array_and_can_be_queried():
    wanted = SubscriptionFactory(event_types=[EventType.SOLD_OUT, EventType.SEATS_AVAILABLE])
    SubscriptionFactory(event_types=[EventType.NEW_SHOWTIME])

    wanted.refresh_from_db()  # read back from the database: a real list, not a string
    matches = Subscription.objects.filter(event_types__contains=[EventType.SOLD_OUT])

    assert wanted.event_types == ["sold_out", "seats_available"]
    assert list(matches) == [wanted]


def test_database_refuses_a_date_range_that_ends_before_it_starts():
    with pytest.raises(IntegrityError), transaction.atomic():
        SubscriptionFactory(date_from=date(2026, 12, 25), date_to=date(2026, 12, 24))


def test_same_day_range_is_allowed():
    subscription = SubscriptionFactory(date_from=date(2026, 12, 25), date_to=date(2026, 12, 25))

    assert subscription.pk is not None


def test_deleting_a_user_deletes_their_watchlists():
    user = UserFactory()
    SubscriptionFactory(user=user)
    SubscriptionFactory()  # someone else's

    user.delete()

    assert Subscription.objects.count() == 1


@pytest.mark.parametrize("target", ["city", "movie", "theatre"])
def test_catalogue_rows_used_by_a_watchlist_cannot_be_deleted(target):
    """PROTECT: deleting catalogue data must never silently delete users' watchlists."""
    city = CityFactory()
    objects = {
        "city": city,
        "movie": MovieFactory(),
        "theatre": TheatreFactory(city=city),
    }
    SubscriptionFactory(city=city, movie=objects["movie"], theatre=objects["theatre"])

    with pytest.raises(ProtectedError):
        objects[target].delete()


def test_str_names_the_movie_or_any_movie():
    user = UserFactory(username="asha")
    city = CityFactory(name="Chennai")

    assert str(SubscriptionFactory(user=user, city=city)) == "asha · any movie in Chennai"
    specific = SubscriptionFactory(user=user, city=city, movie=MovieFactory(title="Jailer 2"))
    assert str(specific) == "asha · Jailer 2 in Chennai"


def test_newest_watchlists_come_first():
    first, second = SubscriptionFactory(), SubscriptionFactory()

    assert list(Subscription.objects.all()) == [second, first]

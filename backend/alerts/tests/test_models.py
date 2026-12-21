"""Tests for ChangeEvent and Notification: the database rules that make alerts "exactly once"."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from django.db import IntegrityError, transaction

from accounts.tests.factories import UserFactory
from alerts.models import ChangeEvent, Notification
from alerts.tests.factories import ChangeEventFactory, NotificationFactory
from catalog.tests.factories import CityFactory, MovieFactory, ShowtimeFactory, TheatreFactory
from watchlists.models import EventType
from watchlists.tests.factories import SubscriptionFactory

pytestmark = pytest.mark.django_db

IST = ZoneInfo("Asia/Kolkata")


# --- Exactly once: enforced by the database -------------------------------------------------------


def test_the_same_event_key_cannot_be_saved_twice():
    ChangeEventFactory(event_key="abc")

    with pytest.raises(IntegrityError), transaction.atomic():
        ChangeEventFactory(event_key="abc")


def test_a_watchlist_is_notified_about_an_event_only_once():
    first = NotificationFactory()

    with pytest.raises(IntegrityError), transaction.atomic():
        NotificationFactory(subscription=first.subscription, event=first.event)


def test_bulk_create_with_ignore_conflicts_skips_duplicates_quietly():
    """What Day 11 will do: insert many notifications at once; existing ones are skipped."""
    existing = NotificationFactory()
    another = SubscriptionFactory()

    Notification.objects.bulk_create(
        [
            Notification(
                user=existing.user, subscription=existing.subscription, event=existing.event
            ),
            Notification(user=another.user, subscription=another, event=existing.event),
        ],
        ignore_conflicts=True,  # ON CONFLICT DO NOTHING
    )

    assert Notification.objects.count() == 2  # only the new one was added


def test_two_users_can_be_notified_about_the_same_event():
    event = ChangeEventFactory()
    NotificationFactory(event=event)
    NotificationFactory(event=event)

    assert event.notifications.count() == 2


# --- What happens when related rows are deleted -------------------------------------------------


def test_deleting_a_showtime_keeps_the_event_and_its_notifications():
    """seed_data --reset replaces showtimes: users must not lose their alerts."""
    notification = NotificationFactory()
    notification.event.showtime.delete()

    notification.event.refresh_from_db()
    assert notification.event.showtime is None
    assert Notification.objects.filter(pk=notification.pk).exists()


def test_deleting_a_watchlist_keeps_the_alerts_it_produced():
    notification = NotificationFactory()
    notification.subscription.delete()

    notification.refresh_from_db()
    assert notification.subscription is None


def test_deleting_a_user_deletes_their_notifications():
    notification = NotificationFactory()
    notification.user.delete()

    assert not Notification.objects.exists()
    assert ChangeEvent.objects.exists()  # events aren't anyone's: they stay


# --- Defaults, ordering and text -----------------------------------------------------------------


def test_notifications_start_unread_and_list_newest_first():
    user = UserFactory()
    older = NotificationFactory(subscription=SubscriptionFactory(user=user))
    newer = NotificationFactory(subscription=SubscriptionFactory(user=user))

    assert older.is_read is False
    assert list(Notification.objects.filter(user=user)) == [newer, older]


def test_describe_a_showtime_event_in_indian_time():
    city = CityFactory(name="Chennai")
    showtime = ShowtimeFactory(
        movie=MovieFactory(title="King"),
        theatre=TheatreFactory(city=city, name="PVR Sathyam"),
        start_time=datetime(2026, 12, 24, 19, 5, tzinfo=IST),
    )
    event = ChangeEventFactory(showtime=showtime)

    assert event.describe() == "King · PVR Sathyam, Chennai · Thu 24 Dec, 7:05 pm"
    assert str(event) == "Seats available again: King · PVR Sathyam, Chennai · Thu 24 Dec, 7:05 pm"


def test_describe_a_new_movie_in_a_city():
    event = ChangeEventFactory(
        type=EventType.NEW_MOVIE_IN_CITY,
        showtime=None,
        theatre=None,
        movie=MovieFactory(title="Dune: Part Three"),
        city=CityFactory(name="Pune"),
        old_status="",
        new_status="",
    )

    assert event.describe() == "Dune: Part Three · Pune"

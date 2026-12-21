"""factory_boy factories for alerts. See catalog/tests/factories.py for how factories work."""

import factory

from alerts.models import ChangeEvent, Notification
from catalog.tests.factories import ShowtimeFactory
from watchlists.models import EventType
from watchlists.tests.factories import SubscriptionFactory


class ChangeEventFactory(factory.django.DjangoModelFactory):
    """A "seats available again" event for a new showtime (sold out -> available).

    city, movie and theatre are taken from the showtime, as the real alert logic will do.
    """

    class Meta:
        model = ChangeEvent

    type = EventType.SEATS_AVAILABLE
    showtime = factory.SubFactory(ShowtimeFactory)
    theatre = factory.SelfAttribute("showtime.theatre")
    movie = factory.SelfAttribute("showtime.movie")
    city = factory.SelfAttribute("theatre.city")
    old_status = "sold_out"
    new_status = "available"
    event_key = factory.Sequence(lambda n: f"test-event-{n}")


class NotificationFactory(factory.django.DjangoModelFactory):
    """An unread notification. The user is the watchlist's owner, as it always is for real."""

    class Meta:
        model = Notification

    subscription = factory.SubFactory(SubscriptionFactory)
    user = factory.SelfAttribute("subscription.user")
    event = factory.SubFactory(ChangeEventFactory)

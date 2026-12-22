"""match_subscriptions() and record_change(), against the database.

The main paths only. Day 12 adds the edge cases the developer picks (see IMPLEMENTATION_PLAN.md).
"""

from datetime import UTC, datetime, timedelta

import pytest
from django.utils import timezone

from alerts.models import ChangeEvent, Notification
from alerts.services import COOLDOWN, ShowtimeData, match_subscriptions, record_change
from alerts.tests.factories import ChangeEventFactory
from catalog.models import Showtime
from catalog.tests.factories import MovieFactory, ShowtimeFactory, TheatreFactory
from watchlists.models import EventType
from watchlists.tests.factories import SubscriptionFactory

pytestmark = pytest.mark.django_db
Status = Showtime.Status


@pytest.fixture
def show():
    """An upcoming show, available, 100 seats left."""
    return ShowtimeFactory()


def soon(minutes=1):
    """A moment just after the test's watchlists were created (they must be older than events)."""
    return timezone.now() + timedelta(minutes=minutes)


def next_slot(minutes=0):
    """The start of the next 10-minute event_key time slot, plus some minutes.

    Lets a test place two changes in *different* slots, so their event_keys differ and only
    the cooldown (or another rule) can stop the second alert, not the unique key.
    """
    slot_seconds = COOLDOWN.total_seconds()
    start = (timezone.now().timestamp() // slot_seconds + 1) * slot_seconds
    return datetime.fromtimestamp(start, tz=UTC) + timedelta(minutes=minutes)


def sell_out(showtime, at):
    return record_change(
        ShowtimeData.from_showtime(showtime, status=Status.SOLD_OUT, seats_left=0), now=at
    )


def restock(showtime, at):
    return record_change(
        ShowtimeData.from_showtime(showtime, status=Status.AVAILABLE, seats_left=20), now=at
    )


class TestMatchSubscriptions:
    def test_finds_matching_watchlists_and_skips_the_rest(self, show):
        city = show.theatre.city
        whole_city = SubscriptionFactory(city=city)
        this_movie_2d = SubscriptionFactory(city=city, movie=show.movie, format="2D")
        SubscriptionFactory()  # another city
        SubscriptionFactory(city=city, is_active=False)  # paused
        SubscriptionFactory(city=city, movie=MovieFactory())  # another movie
        SubscriptionFactory(city=city, format="IMAX_2D")  # another format
        SubscriptionFactory(city=city, event_types=[EventType.SOLD_OUT])  # another event type
        event = ChangeEventFactory(showtime=show, created_at=soon())

        assert set(match_subscriptions(event)) == {whole_city, this_movie_2d}

    def test_a_watchlist_created_after_the_event_does_not_match(self, show):
        event = ChangeEventFactory(showtime=show, created_at=timezone.now() - timedelta(hours=1))
        SubscriptionFactory(city=show.theatre.city)
        assert list(match_subscriptions(event)) == []

    def test_the_date_range_uses_the_shows_indian_date(self, show):
        day = timezone.localdate(show.start_time)
        inside = SubscriptionFactory(city=show.theatre.city, date_from=day, date_to=day)
        SubscriptionFactory(city=show.theatre.city, date_to=day - timedelta(days=1))
        event = ChangeEventFactory(showtime=show, created_at=soon())
        assert list(match_subscriptions(event)) == [inside]

    def test_is_one_query(self, show, django_assert_num_queries):
        SubscriptionFactory.create_batch(3, city=show.theatre.city)
        event = ChangeEventFactory(showtime=show, created_at=soon())
        with django_assert_num_queries(1):
            assert len(list(match_subscriptions(event))) == 3


class TestRecordChange:
    def test_a_status_change_creates_one_event_and_notifies_matching_watchlists(self, show):
        asha = SubscriptionFactory(city=show.theatre.city, movie=show.movie)
        SubscriptionFactory(city=show.theatre.city, movie=MovieFactory())  # not interested

        result = sell_out(show, soon())

        show.refresh_from_db()
        assert (show.status, show.seats_left) == (Status.SOLD_OUT, 0)
        [event] = result.events
        assert (event.type, event.old_status, event.new_status) == (
            EventType.SOLD_OUT,
            Status.AVAILABLE,
            Status.SOLD_OUT,
        )
        assert (event.city, event.movie, event.theatre, event.showtime) == (
            show.theatre.city,
            show.movie,
            show.theatre,
            show,
        )
        [notification] = Notification.objects.all()
        assert (notification.user, notification.subscription) == (asha.user, asha)
        assert result.notifications == 1

    def test_the_same_data_twice_alerts_once(self, show):
        SubscriptionFactory(city=show.theatre.city)
        sell_out(show, soon())
        again = sell_out(show, soon(2))
        assert again.events == []
        assert (ChangeEvent.objects.count(), Notification.objects.count()) == (1, 1)

    def test_a_flapping_show_alerts_once_per_kind_within_the_cooldown(self, show):
        SubscriptionFactory(city=show.theatre.city)
        # 8 and 9 minutes into one time slot, then 1 and 2 minutes into the next: different
        # event_keys, so only the cooldown can stop the repeats.
        sell_out(show, next_slot(8))
        restock(show, next_slot(9))
        sell_out(show, next_slot(11))  # 3 minutes later: no second "sold out"
        restock(show, next_slot(12))  # no second "seats available"

        assert sorted(ChangeEvent.objects.values_list("type", flat=True)) == [
            EventType.SEATS_AVAILABLE,
            EventType.SOLD_OUT,
        ]
        assert Notification.objects.count() == 2
        show.refresh_from_db()
        assert show.status == Status.AVAILABLE  # the state is always saved, alert or not

    def test_after_the_cooldown_the_same_kind_of_change_alerts_again(self, show):
        sell_out(show, soon(1))
        restock(show, soon(2))
        result = sell_out(show, soon(12))
        assert [event.type for event in result.events] == [EventType.SOLD_OUT]

    def test_a_new_showtime_of_a_new_movie_also_announces_the_movie(self):
        theatre = TheatreFactory()
        movie = MovieFactory()
        whole_city = SubscriptionFactory(city=theatre.city)
        result = record_change(new_show_data(movie, theatre, "sim-1"), now=soon())

        assert result.created
        assert [event.type for event in result.events] == [
            EventType.NEW_MOVIE_IN_CITY,
            EventType.NEW_SHOWTIME,
        ]
        movie_event = result.events[0]
        assert (movie_event.theatre, movie_event.showtime) == (None, None)
        assert Notification.objects.filter(subscription=whole_city).count() == 2

    def test_a_second_show_of_the_same_movie_is_only_a_new_showtime(self):
        theatre = TheatreFactory()
        movie = MovieFactory()
        record_change(new_show_data(movie, theatre, "sim-1"), now=next_slot(1))
        # In a later time slot, so a "new movie" event would get a fresh event_key: only the
        # "is this the movie's first show in the city?" check can stop it.
        result = record_change(new_show_data(movie, theatre, "sim-2"), now=next_slot(15))
        assert [event.type for event in result.events] == [EventType.NEW_SHOWTIME]

    def test_bad_data_saves_nothing(self, show):
        with pytest.raises(ValueError, match="Unknown showtime status"):
            record_change(ShowtimeData.from_showtime(show, status="gone"))
        assert ChangeEvent.objects.count() == 0


def new_show_data(movie, theatre, external_id):
    show = ShowtimeFactory.build(movie=movie, theatre=theatre)
    return ShowtimeData.from_showtime(show, source="simulated", external_id=external_id)

"""Day 12: edge cases for alerts/services.py, chosen by the developer (all 8 non-concurrency ones).

1. late-night show date          5. cooldown edges
2. date range edges              6. watchlist created at the same instant as the event
3. combined filters              7. a replayed event_key
4. two watchlists, one user      8. new-movie rules

Concurrency (case 9 and the plan's required test) is in test_concurrency.py.
"""

from datetime import UTC, datetime, time, timedelta

import pytest
from django.utils import timezone

from alerts.models import ChangeEvent, Notification
from alerts.services import (
    COOLDOWN,
    ShowtimeData,
    _notify,
    make_event_key,
    match_subscriptions,
    record_change,
)
from alerts.tests.factories import ChangeEventFactory
from catalog.models import Showtime
from catalog.tests.factories import CityFactory, MovieFactory, ShowtimeFactory, TheatreFactory
from watchlists.models import EventType
from watchlists.tests.factories import SubscriptionFactory

pytestmark = pytest.mark.django_db
Status = Showtime.Status
IST = timezone.get_fixed_timezone(330)  # Indian time, UTC+5:30


def soon(minutes=1):
    return timezone.now() + timedelta(minutes=minutes)


def next_slot(minutes=0):
    """The start of the next 10-minute event_key slot, plus some minutes (see test_services.py)."""
    slot = COOLDOWN.total_seconds()
    start = (timezone.now().timestamp() // slot + 1) * slot
    return datetime.fromtimestamp(start, tz=UTC) + timedelta(minutes=minutes)


def event_for(show, **kwargs):
    """A saved event about `show`, a moment after the test's watchlists were created."""
    return ChangeEventFactory(showtime=show, created_at=soon(), **kwargs)


def change(show, status, at, seats=None):
    seats = 0 if status == Status.SOLD_OUT else (seats or 20)
    return record_change(ShowtimeData.from_showtime(show, status=status, seats_left=seats), now=at)


# --- 1. Late-night show date -------------------------------------------------------------------
class TestLateNightShow:
    def test_a_half_past_midnight_show_belongs_to_the_next_indian_date(self):
        day = timezone.localdate() + timedelta(days=2)
        created = ShowtimeFactory(start_time=datetime.combine(day, time(0, 30), tzinfo=IST))
        # Load it back, as record_change() does: Django returns database times in UTC.
        show = Showtime.objects.get(pk=created.pk)
        # The trap: in UTC this show is still on the *previous* day (19:00 UTC).
        assert show.start_time.date() == day - timedelta(days=1)

        city = show.theatre.city
        that_day = SubscriptionFactory(city=city, date_from=day, date_to=day)
        SubscriptionFactory(
            city=city, date_from=day - timedelta(days=1), date_to=day - timedelta(days=1)
        )

        assert list(match_subscriptions(event_for(show))) == [that_day]


# --- 2. Date range edges -----------------------------------------------------------------------
class TestDateRangeEdges:
    def test_both_ends_of_the_range_are_included_and_open_ends_work(self):
        show = ShowtimeFactory()
        day = timezone.localdate(show.start_time)
        city = show.theatre.city
        matching = {
            SubscriptionFactory(
                city=city, date_from=day, date_to=day + timedelta(days=3)
            ),  # first day
            SubscriptionFactory(
                city=city, date_from=day - timedelta(days=3), date_to=day
            ),  # last day
            SubscriptionFactory(city=city, date_from=day),  # from that day, no end
            SubscriptionFactory(city=city, date_to=day),  # until that day, no start
        }
        SubscriptionFactory(city=city, date_from=day + timedelta(days=1))  # starts the day after
        SubscriptionFactory(city=city, date_to=day - timedelta(days=1))  # ended the day before

        assert set(match_subscriptions(event_for(show))) == matching


# --- 3. Combined filters -----------------------------------------------------------------------
class TestCombinedFilters:
    def test_movie_theatre_and_format_must_all_match(self):
        city = CityFactory()
        sathyam, other_theatre = TheatreFactory(city=city), TheatreFactory(city=city)
        king, other_movie = MovieFactory(), MovieFactory()
        watchlist = SubscriptionFactory(city=city, movie=king, theatre=sathyam, format="IMAX_2D")

        right = ShowtimeFactory(movie=king, theatre=sathyam, format="IMAX_2D")
        assert list(match_subscriptions(event_for(right))) == [watchlist]

        # Each of these gets one of the three wrong, in the same city.
        for wrong in [
            ShowtimeFactory(movie=king, theatre=other_theatre, format="IMAX_2D"),
            ShowtimeFactory(movie=king, theatre=sathyam, format="2D"),
            ShowtimeFactory(movie=other_movie, theatre=sathyam, format="IMAX_2D"),
        ]:
            assert list(match_subscriptions(event_for(wrong))) == []


# --- 4. Two watchlists, one user ---------------------------------------------------------------
class TestTwoWatchlistsOneUser:
    def test_one_notification_per_matching_watchlist(self):
        show = ShowtimeFactory()
        whole_city = SubscriptionFactory(city=show.theatre.city)
        this_movie = SubscriptionFactory(
            user=whole_city.user, city=show.theatre.city, movie=show.movie
        )

        result = change(show, Status.SOLD_OUT, soon())

        assert result.notifications == 2
        rows = Notification.objects.filter(user=whole_city.user)
        assert {n.subscription for n in rows} == {whole_city, this_movie}
        assert {n.event_id for n in rows} == {result.events[0].id}  # the same event, twice

    def test_a_watchlist_with_several_types_matches_each_of_them(self):
        show = ShowtimeFactory()
        watchlist = SubscriptionFactory(
            city=show.theatre.city, event_types=[EventType.SOLD_OUT, EventType.SEATS_AVAILABLE]
        )
        SubscriptionFactory(city=show.theatre.city, event_types=[EventType.CANCELLED])

        change(show, Status.SOLD_OUT, soon(1))
        change(show, Status.AVAILABLE, soon(2))
        change(show, Status.CANCELLED, soon(3))

        types = Notification.objects.filter(subscription=watchlist).values_list(
            "event__type", flat=True
        )
        assert sorted(types) == [EventType.SEATS_AVAILABLE, EventType.SOLD_OUT]


# --- 5. Cooldown edges -------------------------------------------------------------------------
class TestCooldownEdges:
    """sold out at T, seats back at T+1 min, then sold out again at T+9:59 or T+10:00."""

    def sell_out_twice(self, second_after):
        show = ShowtimeFactory()
        # T is 30 s into a slot, so T+9:59 and T+10:00 both fall in the *next* slot: different
        # event_keys, so only the cooldown can decide.
        start = next_slot() + timedelta(seconds=30)
        change(show, Status.SOLD_OUT, start)
        change(show, Status.AVAILABLE, start + timedelta(minutes=1))
        return change(show, Status.SOLD_OUT, start + second_after)

    def test_one_second_before_ten_minutes_is_still_cooling_down(self):
        result = self.sell_out_twice(timedelta(minutes=9, seconds=59))
        assert result.events == []

    def test_exactly_ten_minutes_later_alerts_again(self):
        result = self.sell_out_twice(COOLDOWN)
        assert [event.type for event in result.events] == [EventType.SOLD_OUT]

    def test_the_cooldown_is_per_type(self):
        # A "sold out" a minute ago doesn't stop "seats available" from alerting now.
        show = ShowtimeFactory()
        change(show, Status.SOLD_OUT, soon(1))
        result = change(show, Status.AVAILABLE, soon(2))
        assert [event.type for event in result.events] == [EventType.SEATS_AVAILABLE]

    def test_the_cooldown_is_per_showtime(self):
        first, second = ShowtimeFactory(), ShowtimeFactory()
        change(first, Status.SOLD_OUT, soon(1))
        result = change(second, Status.SOLD_OUT, soon(2))
        assert [event.type for event in result.events] == [EventType.SOLD_OUT]


# --- 6. Same-instant watchlist -----------------------------------------------------------------
class TestSameInstant:
    def test_a_watchlist_created_at_the_events_exact_time_matches(self):
        show = ShowtimeFactory()
        watchlist = SubscriptionFactory(city=show.theatre.city)
        event = ChangeEventFactory(showtime=show, created_at=watchlist.created_at)
        assert list(match_subscriptions(event)) == [watchlist]

    def test_one_microsecond_later_does_not(self):
        show = ShowtimeFactory()
        watchlist = SubscriptionFactory(city=show.theatre.city)
        event = ChangeEventFactory(
            showtime=show, created_at=watchlist.created_at - timedelta(microseconds=1)
        )
        assert list(match_subscriptions(event)) == []


# --- 7. Replayed event_key ---------------------------------------------------------------------
class TestReplayedEventKey:
    def test_a_change_already_recorded_elsewhere_creates_nothing_new(self):
        """Another worker already saved this exact change (same event_key). The cooldown can't
        see it (that row has no showtime link), so only the unique key stops a second alert."""
        show = ShowtimeFactory()
        SubscriptionFactory(city=show.theatre.city)
        at = soon()
        ChangeEventFactory(
            showtime=None,
            theatre=show.theatre,
            movie=show.movie,
            city=show.theatre.city,
            event_key=make_event_key(EventType.SOLD_OUT, show.id, Status.SOLD_OUT, at=at),
        )

        result = change(show, Status.SOLD_OUT, at)

        assert result.events == []
        assert Notification.objects.count() == 0
        show.refresh_from_db()
        assert show.status == Status.SOLD_OUT  # the new state is saved regardless

    def test_notifying_twice_for_one_event_keeps_one_row_per_watchlist(self):
        show = ShowtimeFactory()
        SubscriptionFactory(city=show.theatre.city)
        event = event_for(show)
        _notify(event, soon())
        _notify(event, soon())  # ON CONFLICT DO NOTHING: no error, no duplicate
        assert Notification.objects.count() == 1


# --- 8. New-movie rules ------------------------------------------------------------------------
class TestNewMovieRules:
    def record_new_show(self, movie, theatre, external_id="sim-new"):
        data = ShowtimeData.from_showtime(
            ShowtimeFactory.build(movie=movie, theatre=theatre),
            source="sim",
            external_id=external_id,
        )
        return [event.type for event in record_change(data, now=soon()).events]

    @pytest.mark.parametrize(
        "other_show",
        [
            {"status": Status.CANCELLED},  # cancelled shows don't count as "showing"
            {"start_time": timezone.now() - timedelta(days=1)},  # nor do past ones
        ],
        ids=["only-cancelled", "only-past"],
    )
    def test_cancelled_or_past_shows_dont_count(self, other_show):
        theatre, movie = TheatreFactory(), MovieFactory()
        ShowtimeFactory(movie=movie, theatre=theatre, **other_show)
        assert self.record_new_show(movie, theatre) == [
            EventType.NEW_MOVIE_IN_CITY,
            EventType.NEW_SHOWTIME,
        ]

    def test_shows_in_another_city_dont_count(self):
        theatre, movie = TheatreFactory(), MovieFactory()
        ShowtimeFactory(movie=movie)  # an upcoming show, but in a different city
        assert EventType.NEW_MOVIE_IN_CITY in self.record_new_show(movie, theatre)

    def test_an_upcoming_show_in_the_same_city_does(self):
        theatre, movie = TheatreFactory(), MovieFactory()
        ShowtimeFactory(movie=movie, theatre=TheatreFactory(city=theatre.city))
        assert self.record_new_show(movie, theatre) == [EventType.NEW_SHOWTIME]

    def test_a_new_show_that_is_already_cancelled_announces_nothing(self):
        theatre, movie = TheatreFactory(), MovieFactory()
        data = ShowtimeData.from_showtime(
            ShowtimeFactory.build(movie=movie, theatre=theatre, status=Status.CANCELLED),
            source="sim",
            external_id="sim-cancelled",
        )
        assert record_change(data, now=soon()).events == []

    def test_the_new_movie_event_only_reaches_broad_watchlists(self):
        """The rule kept on Day 12: no theatre, format or dates on the event, so only watchlists
        that leave those empty get it. Narrow ones hear through their own new_showtime event."""
        theatre, movie = TheatreFactory(), MovieFactory()
        broad = SubscriptionFactory(city=theatre.city, movie=movie)
        SubscriptionFactory(
            city=theatre.city, movie=movie, theatre=TheatreFactory(city=theatre.city)
        )
        SubscriptionFactory(city=theatre.city, movie=movie, format="IMAX_3D")

        self.record_new_show(movie, theatre)

        movie_event = ChangeEvent.objects.get(type=EventType.NEW_MOVIE_IN_CITY)
        assert list(movie_event.notifications.values_list("subscription", flat=True)) == [broad.id]


def test_negative_seats_are_refused():
    show = ShowtimeFactory()
    with pytest.raises(ValueError, match="negative"):
        record_change(ShowtimeData.from_showtime(show, seats_left=-1))

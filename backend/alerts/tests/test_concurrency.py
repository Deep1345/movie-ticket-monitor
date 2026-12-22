"""Day 12: two workers handling the same showtime at the same moment.

These tests use real threads, each with its own PostgreSQL connection, and transaction=True,
so every record_change() really commits, and the row lock and unique index really decide
who goes first. (Normal tests run inside one transaction that is rolled back at the end, where
two connections could never see each other's work.)

To make the race certain rather than lucky, detect_changes() is slowed down by 0.3 seconds. The
first worker holds its transaction open while it "thinks", and the second arrives in that gap.
"""

import threading
import time
from datetime import timedelta

import pytest
from django.db import connection
from django.utils import timezone

from alerts import services
from alerts.models import ChangeEvent, Notification
from alerts.services import ShowtimeData, record_change
from catalog.models import Showtime
from catalog.tests.factories import MovieFactory, ShowtimeFactory, TheatreFactory
from watchlists.models import EventType
from watchlists.tests.factories import SubscriptionFactory

pytestmark = pytest.mark.django_db(transaction=True)
Status = Showtime.Status


@pytest.fixture
def seen_states(monkeypatch):
    """Slow detect_changes() down, and record the `old` state each call saw."""
    seen = []
    original = services.detect_changes

    def slow_detect_changes(old, new, *, at):
        seen.append(old.status if old else None)
        time.sleep(0.3)
        return original(old, new, at=at)

    monkeypatch.setattr(services, "detect_changes", slow_detect_changes)
    return seen


def run_together(work, count=2):
    """Run work() in `count` threads that all start at the same moment. Returns their results
    (or raises the first error one of them hit)."""
    start = threading.Barrier(count)
    results, errors = [], []

    def worker():
        try:
            start.wait()
            results.append(work())
        except Exception as error:  # report it to the test instead of losing it in the thread
            errors.append(error)
        finally:
            connection.close()  # each thread has its own connection; close it

    threads = [threading.Thread(target=worker) for _ in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    if errors:
        raise errors[0]
    return results


def test_two_updates_to_one_show_produce_one_event(seen_states):
    """The plan's required test (D12.S3): two workers sell out the same show at once."""
    show = ShowtimeFactory()
    SubscriptionFactory(city=show.theatre.city)
    data = ShowtimeData.from_showtime(show, status=Status.SOLD_OUT, seats_left=0)
    now = timezone.now() + timedelta(minutes=1)

    results = run_together(lambda: record_change(data, now=now))

    assert sorted(len(result.events) for result in results) == [0, 1]
    assert ChangeEvent.objects.count() == 1
    assert Notification.objects.count() == 1
    # The proof that the *row lock* did it (and not just the unique event_key): the second
    # worker waited, and then read the first one's result, "sold out", as its old state.
    assert seen_states == [Status.AVAILABLE, Status.SOLD_OUT]


def test_two_creates_of_one_new_show_produce_one_show_and_one_event(seen_states):
    """Case 9: two workers see the same brand-new show at once. There is no row to lock yet,
    so the unique (source, external_id) constraint decides: one INSERT wins, the other waits
    for it, gets an IntegrityError in its savepoint, and carries on as an update."""
    theatre, movie = TheatreFactory(), MovieFactory()
    SubscriptionFactory(city=theatre.city)
    data = ShowtimeData.from_showtime(
        ShowtimeFactory.build(movie=movie, theatre=theatre), source="sim", external_id="sim-race"
    )
    now = timezone.now() + timedelta(minutes=1)

    results = run_together(lambda: record_change(data, now=now))

    assert sorted(result.created for result in results) == [False, True]
    assert Showtime.objects.filter(source="sim").count() == 1
    assert sorted(ChangeEvent.objects.values_list("type", flat=True)) == [
        EventType.NEW_MOVIE_IN_CITY,
        EventType.NEW_SHOWTIME,
    ]
    assert Notification.objects.count() == 2
    # The loser became an update: it saw the winner's show as its old state.
    assert sorted(seen_states, key=str) == [None, Status.AVAILABLE]

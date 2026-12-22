"""Unit tests for detect_changes(): a pure function, so no database is needed."""

from datetime import UTC, datetime, timedelta

import pytest

from alerts.services import COOLDOWN, ShowtimeState, detect_changes, make_event_key
from catalog.models import Showtime
from watchlists.models import EventType

Status = Showtime.Status
AT = datetime(2026, 12, 24, 13, 30, tzinfo=UTC)


def state(status, seats=50, showtime_id=7):
    return ShowtimeState(showtime_id=showtime_id, status=status, seats_left=seats)


def types(old, new):
    """Just the event types detect_changes() finds for old -> new."""
    return [change.type for change in detect_changes(old, new, at=AT)]


class TestNewShowtime:
    def test_a_new_show_is_a_new_showtime_event(self):
        [change] = detect_changes(None, state(Status.AVAILABLE), at=AT)
        assert change.type == EventType.NEW_SHOWTIME
        assert change.old_status == ""  # it had no status before
        assert change.new_status == Status.AVAILABLE

    @pytest.mark.parametrize("status", [Status.FILLING_FAST, Status.SOLD_OUT])
    def test_a_new_show_that_is_already_busy_is_still_news(self, status):
        assert types(None, state(status)) == [EventType.NEW_SHOWTIME]

    def test_a_new_show_that_is_already_cancelled_is_not_news(self):
        assert types(None, state(Status.CANCELLED)) == []


# Every (old status -> new status) pair, and the event it should produce (None = no alert).
TRANSITIONS = [
    (Status.AVAILABLE, Status.FILLING_FAST, EventType.FILLING_FAST),
    (Status.AVAILABLE, Status.SOLD_OUT, EventType.SOLD_OUT),
    (Status.AVAILABLE, Status.CANCELLED, EventType.CANCELLED),
    (Status.FILLING_FAST, Status.AVAILABLE, None),  # bookable all along
    (Status.FILLING_FAST, Status.SOLD_OUT, EventType.SOLD_OUT),
    (Status.FILLING_FAST, Status.CANCELLED, EventType.CANCELLED),
    (Status.SOLD_OUT, Status.AVAILABLE, EventType.SEATS_AVAILABLE),
    (Status.SOLD_OUT, Status.FILLING_FAST, EventType.SEATS_AVAILABLE),  # a few seats came back
    (Status.SOLD_OUT, Status.CANCELLED, EventType.CANCELLED),
    (Status.CANCELLED, Status.AVAILABLE, EventType.SEATS_AVAILABLE),  # the show is back on
    (Status.CANCELLED, Status.FILLING_FAST, EventType.SEATS_AVAILABLE),
    (Status.CANCELLED, Status.SOLD_OUT, None),  # back on, but you still can't book
]


@pytest.mark.parametrize(("old", "new", "expected"), TRANSITIONS)
def test_status_change(old, new, expected):
    assert types(state(old), state(new)) == ([expected] if expected else [])


@pytest.mark.parametrize("status", Status.values)
def test_only_the_seat_count_changing_is_not_an_alert(status):
    assert types(state(status, seats=50), state(status, seats=12)) == []


def test_the_event_records_both_statuses():
    [change] = detect_changes(state(Status.SOLD_OUT), state(Status.AVAILABLE), at=AT)
    assert (change.old_status, change.new_status) == (Status.SOLD_OUT, Status.AVAILABLE)


class TestEventKey:
    def key(self, old=Status.SOLD_OUT, new=Status.AVAILABLE, showtime_id=7, at=AT):
        before, after = state(old, showtime_id=showtime_id), state(new, showtime_id=showtime_id)
        return detect_changes(before, after, at=at)[0].event_key

    def test_is_a_64_character_hex_fingerprint(self):
        key = self.key()
        assert len(key) == 64
        int(key, 16)  # only hex digits, or this raises

    def test_the_same_change_gives_the_same_key(self):
        # This is what lets the unique constraint refuse a duplicate.
        assert self.key() == self.key()
        assert self.key(at=AT) == self.key(at=AT + timedelta(minutes=1))  # same 10-minute slot

    def test_a_different_showtime_status_or_type_gives_a_different_key(self):
        keys = {
            self.key(),
            self.key(showtime_id=8),
            self.key(new=Status.FILLING_FAST),  # same type, different new status
            self.key(old=Status.AVAILABLE, new=Status.SOLD_OUT),  # a different type
        }
        assert len(keys) == 4

    def test_the_same_change_in_a_later_time_slot_gets_a_new_key(self):
        # A show that sells out on Monday and again on Friday must be able to alert twice.
        assert self.key() != self.key(at=AT + COOLDOWN)

    def test_make_event_key_depends_on_every_part(self):
        assert make_event_key("a", 1, at=AT) != make_event_key("a", 2, at=AT)
        assert make_event_key("a", 1, at=AT) != make_event_key("b", 1, at=AT)

"""The alert logic: turn a change to a showtime into the right notifications, exactly once.

Three functions, used in this order (see docs/alerts-design.md for the whole flow):

    record_change(data)          save the showtime's new state, then for each change found:
      ├─ detect_changes(old, new)    what changed? (pure: no database, no clock)
      └─ match_subscriptions(event)  whose watchlists does that change fit? (one query)

Everything that writes data goes through record_change(). Views, management commands, Celery tasks
and the provider sync (Day 18) only *call* it. They never create events or notifications themselves,
so the rules below live in exactly one place.

"Exactly once" has three layers:
1. a row lock (select_for_update): two updates to the same showtime run one after the other, so
   the second one sees the first one's result and finds nothing new to report;
2. a cooldown: the same kind of change to the same showtime alerts at most once per 10 minutes, so
   a show flickering between sold out and available doesn't spam anyone;
3. unique constraints in the database (ChangeEvent.event_key, and one notification per watchlist
   and event): a backstop for anything that slips past 1 and 2.
"""

import hashlib
import logging
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from catalog.models import Showtime
from watchlists.models import EventType, Subscription

from . import delivery
from .models import ChangeEvent, Notification

logger = logging.getLogger(__name__)

# The same kind of change to the same showtime alerts at most once in this window.
COOLDOWN = timedelta(minutes=10)

Status = Showtime.Status

# Statuses where you can't buy a ticket. Leaving one of these for a bookable status is
# "seats available again".
UNBOOKABLE = {Status.SOLD_OUT, Status.CANCELLED}
BOOKABLE = {Status.AVAILABLE, Status.FILLING_FAST}


# ---------------------------------------------------------------------------------------------
# Plain data passed between the functions
# ---------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class ShowtimeState:
    """The part of a showtime that alerts care about, at one moment. Input to detect_changes()."""

    showtime_id: int
    status: str
    seats_left: int


@dataclass(frozen=True)
class DetectedChange:
    """One change found by detect_changes(). Not saved yet: record_change() turns it into a
    ChangeEvent row."""

    type: str  # an EventType value, e.g. "seats_available"
    old_status: str  # "" for a new showtime (it had no status before)
    new_status: str
    event_key: str  # the fingerprint that ChangeEvent.event_key stores (unique)


@dataclass(frozen=True)
class ShowtimeData:
    """A showtime as a provider (or simulate_change) describes it: what record_change() receives.

    (source, external_id) says *which* showtime this is. If no showtime has them yet, a new
    one is created.
    """

    source: str
    external_id: str
    movie_id: int
    theatre_id: int
    start_time: datetime
    format: str
    language: str
    price: Decimal
    status: str
    seats_left: int
    screen_name: str = ""

    @classmethod
    def from_showtime(cls, showtime, **changes):
        """The data of an existing showtime, with some fields changed. For example:

        ShowtimeData.from_showtime(show, status="sold_out", seats_left=0)
        """
        data = cls(
            source=showtime.source,
            external_id=showtime.external_id,
            movie_id=showtime.movie_id,
            theatre_id=showtime.theatre_id,
            start_time=showtime.start_time,
            format=showtime.format,
            language=showtime.language,
            price=showtime.price,
            status=showtime.status,
            seats_left=showtime.seats_left,
            screen_name=showtime.screen_name,
        )
        return replace(data, **changes)


@dataclass
class ChangeResult:
    """What record_change() did, for the caller to print or log."""

    showtime: Showtime
    created: bool  # True if this showtime didn't exist before
    events: list = field(default_factory=list)  # the ChangeEvent rows saved
    notifications: int = 0  # how many Notification rows were created


# ---------------------------------------------------------------------------------------------
# 1. detect_changes: what changed?
# ---------------------------------------------------------------------------------------------
def make_event_key(*parts, at):
    """A 64-character fingerprint of a change: sha256 of the parts plus a 10-minute time slot.

    Why a time slot? Without it, "seats available again for show 42" would have the same key
    every time it happens, so the unique constraint would allow it only once *ever*. With
    it, the same change within one slot gets the same key (a duplicate is refused), and a
    change in a later slot gets a new key. The cooldown already keeps repeats at least 10
    minutes apart, so a legitimate repeat always falls in a new slot.
    """
    time_slot = int(at.timestamp() // COOLDOWN.total_seconds())
    text = "|".join(str(part) for part in (*parts, time_slot))
    return hashlib.sha256(text.encode()).hexdigest()


def detect_changes(old, new, *, at):
    """Compare a showtime before (`old`) and after (`new`) and list the changes users can be
    alerted about.

    `old` is None for a showtime we've never seen. Both are ShowtimeState objects, and `at` is
    when the change happened. This is a *pure* function: no database, no clock, so it's easy
    to test and always gives the same answer for the same input.

    Status changes and what they mean:
        (nothing) -> any but cancelled         new_showtime
        sold_out/cancelled -> available/fast   seats_available (you can book again)
        available -> filling_fast              filling_fast
        available/filling_fast -> sold_out     sold_out
        anything else -> cancelled             cancelled
        filling_fast -> available              nothing (it was bookable all along)
        same status (only seats changed)       nothing
    """
    events = []

    def add(event_type):
        old_status = old.status if old else ""
        key = make_event_key(event_type, new.showtime_id, new.status, at=at)
        events.append(DetectedChange(event_type, old_status, new.status, key))

    if old is None:
        # A show announced as already cancelled isn't news to anyone.
        if new.status != Status.CANCELLED:
            add(EventType.NEW_SHOWTIME)
        return events

    if old.status == new.status:
        return events  # only the seat count moved: not an alert on its own

    if new.status == Status.CANCELLED:
        add(EventType.CANCELLED)
    elif old.status in UNBOOKABLE and new.status in BOOKABLE:
        add(EventType.SEATS_AVAILABLE)
    elif old.status == Status.AVAILABLE and new.status == Status.FILLING_FAST:
        add(EventType.FILLING_FAST)
    elif old.status in BOOKABLE and new.status == Status.SOLD_OUT:
        add(EventType.SOLD_OUT)
    # Anything left (filling_fast -> available, cancelled -> sold_out) isn't worth an alert.
    return events


# ---------------------------------------------------------------------------------------------
# 2. match_subscriptions: whose watchlists does this event fit?
# ---------------------------------------------------------------------------------------------
def match_subscriptions(event):
    """The active watchlists that should hear about `event` (a saved ChangeEvent), as ONE query.

    Rules (docs/alerts-design.md, step 2). An empty field on the watchlist means "any":
    - active, in the event's city, and created at or before the event (a new watchlist
      doesn't get alerts about older changes);
    - movie, theatre and format: empty, or equal to the event's;
    - date_from / date_to: empty, or the show's date (in Indian time) is inside the range;
    - event_types: empty (= every type), or it contains the event's type.

    An event that has no theatre or showtime ("new movie in the city") only matches
    watchlists that leave those fields empty. A watchlist for "King at PVR Sathyam" waits
    for the new_showtime event at PVR Sathyam instead.
    """
    showtime = event.showtime
    # Q(theatre_id=None) becomes "IS NULL" in SQL, so for an event without a theatre the theatre
    # rule is just "the watchlist's theatre is empty", which is what we want.
    matches = (
        Subscription.objects.filter(
            is_active=True,
            city_id=event.city_id,
            created_at__lte=event.created_at,
        )
        .filter(Q(movie__isnull=True) | Q(movie_id=event.movie_id))
        .filter(Q(theatre__isnull=True) | Q(theatre_id=event.theatre_id))
        # event_types is a PostgreSQL array: "= '{}'" (empty) or "@> '{sold_out}'" (contains).
        .filter(Q(event_types=[]) | Q(event_types__contains=[event.type]))
    )
    if showtime is None:
        # No show, so no format or date to compare: only "any format, any date" watchlists fit.
        return matches.filter(format="", date_from__isnull=True, date_to__isnull=True)

    show_date = timezone.localdate(showtime.start_time)  # the show's date in Indian time
    return (
        matches.filter(Q(format="") | Q(format=showtime.format))
        .filter(Q(date_from__isnull=True) | Q(date_from__lte=show_date))
        .filter(Q(date_to__isnull=True) | Q(date_to__gte=show_date))
    )


# ---------------------------------------------------------------------------------------------
# 3. record_change: save the new state, and alert the right people
# ---------------------------------------------------------------------------------------------
def record_change(data, *, now=None):
    """Save one showtime's latest state, and create the events and notifications it causes.

    `data` is a ShowtimeData. `now` is only for tests; it defaults to the current time.

    Everything runs in one transaction: either the new state, its events and their
    notifications are all saved, or (on any error) none of them are.
    """
    now = now or timezone.now()
    _check(data)

    with transaction.atomic():
        showtime, created = _lock_or_create(data)
        old = None if created else _state(showtime)

        if not created:
            # Copy the provider's values onto the locked row.
            for name in ("start_time", "format", "language", "price", "status", "seats_left"):
                setattr(showtime, name, getattr(data, name))
            showtime.screen_name = data.screen_name
            showtime.save()

        result = ChangeResult(showtime=showtime, created=created)

        changes = [
            change
            for change in detect_changes(old, _state(showtime), at=now)
            if not _cooling_down(showtime, change, now)
        ]
        if created and changes and _first_show_of_movie_in_city(showtime, now):
            key = make_event_key(
                EventType.NEW_MOVIE_IN_CITY, showtime.theatre.city_id, showtime.movie_id, at=now
            )
            changes.insert(0, DetectedChange(EventType.NEW_MOVIE_IN_CITY, "", "", key))

        telegram_users = set()
        for change in changes:
            event = _save_event(showtime, change, now)
            if event is None:
                continue  # someone already saved this exact change: they notified people too
            result.events.append(event)
            result.notifications += _notify(event, now)
            # Day 11b: queue the Telegram copies (only for linked users whose watchlist has
            # Telegram on). They are sent after the commit, never inside this transaction.
            telegram_users |= delivery.queue_deliveries(event)
        delivery.send_pending_after_commit(telegram_users)

    # The message is for people; the extra fields are for log tools (JSON in production), so
    # you can search e.g. for one event_key and find the request or command that created it.
    # str(): a new event's type is an EventType member; logs want the plain "sold_out".
    event_types = [str(event.type) for event in result.events]
    logger.info(
        "record_change %s:%s created=%s events=%s notifications=%s",
        data.source,
        data.external_id,
        created,
        event_types,
        result.notifications,
        extra={
            "showtime_id": showtime.id,
            "new_showtime": created,
            "old_status": old.status if old else None,
            "new_status": showtime.status,
            "event_ids": [event.id for event in result.events],
            "event_types": event_types,
            "event_keys": [event.event_key for event in result.events],
            "notifications": result.notifications,
        },
    )
    return result


def _check(data):
    """Refuse obviously broken input before touching the database."""
    if data.status not in Status.values:
        raise ValueError(f"Unknown showtime status {data.status!r}.")
    if data.seats_left < 0:
        raise ValueError("seats_left can't be negative.")


def _state(showtime):
    return ShowtimeState(showtime.id, showtime.status, showtime.seats_left)


def _lock_or_create(data):
    """Return (showtime, created). An existing showtime comes back *locked* until the
    transaction ends: another record_change() for the same showtime waits here.

    A brand-new showtime has no row to lock yet. If two callers create it at the same moment,
    the unique (source, external_id) constraint lets one of them in. The other gets an
    IntegrityError, so it locks the row the first one made and carries on as an update.
    """
    lookup = Showtime.objects.select_for_update().select_related("theatre", "movie")
    showtime = lookup.filter(source=data.source, external_id=data.external_id).first()
    if showtime:
        return showtime, False
    try:
        # A savepoint: if the INSERT fails, only it is undone, not the whole transaction.
        with transaction.atomic():
            showtime = Showtime.objects.create(
                source=data.source,
                external_id=data.external_id,
                movie_id=data.movie_id,
                theatre_id=data.theatre_id,
                start_time=data.start_time,
                format=data.format,
                language=data.language,
                price=data.price,
                status=data.status,
                seats_left=data.seats_left,
                screen_name=data.screen_name,
            )
    except IntegrityError:
        return lookup.get(source=data.source, external_id=data.external_id), False
    return lookup.get(pk=showtime.pk), True


def _cooling_down(showtime, change, now):
    """True if the same kind of change was recorded for this showtime in the last 10 minutes.

    Example: available -> sold out -> available -> sold out -> available within a few minutes
    gives one "sold out" and one "seats available" alert, not two of each.
    """
    return ChangeEvent.objects.filter(
        showtime=showtime, type=change.type, created_at__gt=now - COOLDOWN
    ).exists()


def _first_show_of_movie_in_city(showtime, now):
    """True if this new showtime is the movie's only upcoming, not-cancelled show in its city.

    Same meaning as "showing in a city" on the website: past and cancelled shows don't count.
    """
    others = (
        Showtime.objects.filter(
            movie_id=showtime.movie_id,
            theatre__city_id=showtime.theatre.city_id,
            start_time__gte=now,
        )
        .exclude(status=Status.CANCELLED)
        .exclude(pk=showtime.pk)
    )
    return not others.exists()


def _save_event(showtime, change, now):
    """Save a ChangeEvent, or return None if one with the same event_key already exists."""
    is_movie_event = change.type == EventType.NEW_MOVIE_IN_CITY
    event, created = ChangeEvent.objects.get_or_create(
        event_key=change.event_key,
        defaults={
            "type": change.type,
            "city_id": showtime.theatre.city_id,
            "movie_id": showtime.movie_id,
            # "New movie in the city" is about the city, not one theatre or show.
            "theatre_id": None if is_movie_event else showtime.theatre_id,
            "showtime": None if is_movie_event else showtime,
            "old_status": change.old_status,
            "new_status": change.new_status,
            "created_at": now,
        },
    )
    return event if created else None


def _notify(event, now):
    """Create one Notification per matching watchlist. Returns how many watchlists matched.

    record_change() only calls this for a brand-new event, which can't have notifications yet,
    so that number is also how many rows were created.

    ignore_conflicts=True turns the INSERT into "INSERT ... ON CONFLICT DO NOTHING": if a row
    for the same (watchlist, event) is already there, the database skips it instead of failing.
    """
    matches = match_subscriptions(event).only("id", "user_id")
    notifications = [
        Notification(user_id=sub.user_id, subscription_id=sub.id, event=event, created_at=now)
        for sub in matches
    ]
    Notification.objects.bulk_create(notifications, ignore_conflicts=True)
    return len(notifications)

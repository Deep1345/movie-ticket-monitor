"""What a theatre manager can do to a show, and the rules for it.

Every change goes through alerts.services.record_change(), exactly like simulate_change and
(later) the provider sync. So a manager marking a show "Sold out" creates the same ChangeEvent,
the same Notifications for matching watchlists, and the same Telegram messages. This module
only decides *whether* a change is allowed and *what* the new state is.

    action                         new state                  alert (from detect_changes)
    add_show                       available, N seats         New showtime (+ New movie in city)
    change_status "filling_fast"   filling fast               Filling fast (from available)
    change_status "sold_out"       sold out, 0 seats          Sold out
    change_status "available"      available, N seats         Seats available (from sold out)
    change_status "cancelled"      cancelled (final)          Cancelled
    edit_show                      new price / seats / screen none
    delete_show                    gone (only if nobody was alerted about it)

Shows that have started, and cancelled shows, can't be changed any more.
"""

import logging
import uuid
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework import exceptions, status

from alerts.models import ChangeEvent, Notification
from alerts.services import ShowtimeData, record_change
from catalog.models import Showtime, Theatre

logger = logging.getLogger(__name__)

Status = Showtime.Status
SOURCE = "manager"  # Showtime.source of shows added by managers
MAX_DAYS_AHEAD = 30  # how far ahead a new show can be scheduled


class ShowLocked(exceptions.APIException):
    """409 Conflict: the show can't be changed in its current state."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "show_locked"
    default_detail = "This show has started or was cancelled, so it can't be changed."


class AlreadyAlerted(exceptions.APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "already_alerted"
    default_detail = (
        "People were already alerted about this show, so it can't be deleted. Cancel it instead."
    )


def managed_theatres(user):
    """The theatres `user` manages (none for a normal user)."""
    return Theatre.objects.filter(manager_roles__user=user)


def is_manager(user):
    return user.is_authenticated and user.theatre_roles.exists()


def managed_showtimes(user):
    return Showtime.objects.filter(theatre__manager_roles__user=user)


# ---------------------------------------------------------------------------------------------
# Checks shared by the actions
# ---------------------------------------------------------------------------------------------
def _invalid(field, message):
    """A 400 error on one field, in the API's usual format."""
    return exceptions.ValidationError({field: [message]})


def ensure_changeable(showtime, now=None):
    now = now or timezone.now()
    if showtime.status == Status.CANCELLED:
        raise ShowLocked("This show was cancelled. Cancelling is final.")
    if showtime.start_time <= now:
        raise ShowLocked("This show has already started.")


def find_clash(theatre, screen_name, start_time, runtime_minutes, exclude_id=None):
    """Another (not cancelled) show on the same screen at an overlapping time, or None.

    A show runs from its start time for its movie's runtime. Shows without a screen name can't
    clash (we don't know where they play).
    """
    if not screen_name:
        return None
    end_time = start_time + timedelta(minutes=runtime_minutes)
    # No movie runs longer than 6 hours, so only shows starting within 6 hours can overlap.
    nearby = (
        Showtime.objects.filter(
            theatre=theatre,
            screen_name__iexact=screen_name,
            start_time__gt=start_time - timedelta(hours=6),
            start_time__lt=end_time,
        )
        .exclude(status=Status.CANCELLED)
        .exclude(pk=exclude_id)
        .select_related("movie")
    )
    for other in nearby:
        other_end = other.start_time + timedelta(minutes=other.movie.runtime_minutes)
        if other.start_time < end_time and other_end > start_time:
            return other
    return None


def _clash_message(other):
    start = _time(other.start_time)
    end = _time(other.start_time + timedelta(minutes=other.movie.runtime_minutes))
    return f"{other.screen_name} is busy then: {other.movie.title}, {start} to {end}."


def _time(value):
    return timezone.localtime(value).strftime("%-I:%M %p").replace("AM", "am").replace("PM", "pm")


def _log(user, action, showtime, result=None, **details):
    """One line per manager action; with Day 13's request id, it traces who did what."""
    logger.info(
        "manager %s: %s showtime %s",
        user.username,
        action,
        showtime.id,
        extra={
            "manager_id": user.id,
            "action": action,
            "showtime_id": showtime.id,
            "theatre_id": showtime.theatre_id,
            "alerts_created": result.notifications if result else 0,
            **details,
        },
    )


def _locked_copy(showtime_id):
    """Re-read the show with a row lock, so two managers acting at once go one after the other
    and the second one sees the first one's change (e.g. can't sell out a cancelled show)."""
    return Showtime.objects.select_for_update().select_related("movie").get(pk=showtime_id)


# ---------------------------------------------------------------------------------------------
# The actions
# ---------------------------------------------------------------------------------------------
def add_show(
    *, user, theatre, movie, start_time, format, price, seats_left, language="", screen_name=""
):
    """Schedule a new show (language defaults to the movie's). Returns a ChangeResult."""
    now = timezone.now()
    if start_time <= now:
        raise _invalid("start_time", "Pick a time in the future.")
    if start_time > now + timedelta(days=MAX_DAYS_AHEAD):
        raise _invalid("start_time", f"Shows can be scheduled up to {MAX_DAYS_AHEAD} days ahead.")
    clash = find_clash(theatre, screen_name, start_time, movie.runtime_minutes)
    if clash:
        raise _invalid("start_time", _clash_message(clash))

    data = ShowtimeData(
        source=SOURCE,
        # A random id: managers' shows have no provider id. "mgr-" makes them easy to spot.
        external_id=f"mgr-{uuid.uuid4().hex[:16]}",
        movie_id=movie.id,
        theatre_id=theatre.id,
        start_time=start_time,
        format=format,
        language=language or movie.language,
        price=price,
        status=Status.AVAILABLE,
        seats_left=seats_left,
        screen_name=screen_name,
    )
    result = record_change(data)
    _log(user, "add", result.showtime, result)
    return result


def change_status(*, user, showtime, new_status, seats_left=None):
    """Mark a show available, filling fast, sold out or cancelled."""
    with transaction.atomic():
        show = _locked_copy(showtime.id)
        ensure_changeable(show)
        if new_status == show.status:
            label = Status(new_status).label.lower()
            raise _invalid("status", f"The show is already {label}.")

        if new_status == Status.SOLD_OUT:
            seats = 0
        elif new_status == Status.CANCELLED:
            seats = show.seats_left
        else:  # available or filling fast: there must be seats to sell
            seats = seats_left if seats_left is not None else show.seats_left
            if seats < 1:
                raise _invalid("seats_left", "How many seats are free again? Enter at least 1.")

        old_status = show.status
        result = record_change(
            ShowtimeData.from_showtime(show, status=new_status, seats_left=seats)
        )
    _log(user, "status", result.showtime, result, old_status=old_status, new_status=new_status)
    return result


def edit_show(*, user, showtime, **changes):
    """Change the price, seats left or screen. These never alert anyone."""
    with transaction.atomic():
        show = _locked_copy(showtime.id)
        ensure_changeable(show)
        if "seats_left" in changes and show.status == Status.SOLD_OUT:
            raise _invalid(
                "seats_left", "This show is sold out. Use Reopen to put seats back on sale."
            )
        screen = changes.get("screen_name", show.screen_name)
        if screen != show.screen_name:
            clash = find_clash(
                show.theatre, screen, show.start_time, show.movie.runtime_minutes, show.id
            )
            if clash:
                raise _invalid("screen_name", _clash_message(clash))
        result = record_change(ShowtimeData.from_showtime(show, **changes))
    _log(user, "edit", result.showtime, result, fields=sorted(changes))
    return result


def delete_show(*, user, showtime):
    """Delete a show nobody has been alerted about (e.g. one added by mistake).

    Once someone got an alert about it, deleting would make the show silently disappear for
    them, so it must be cancelled instead (which tells them).
    """
    with transaction.atomic():
        show = _locked_copy(showtime.id)
        if show.start_time <= timezone.now():
            raise ShowLocked("This show has already started.")
        if Notification.objects.filter(event__showtime=show).exists():
            raise AlreadyAlerted()
        _log(user, "delete", show)
        # Its events reached nobody, so they go too (they'd only point at a missing show).
        ChangeEvent.objects.filter(showtime=show).delete()
        show.delete()

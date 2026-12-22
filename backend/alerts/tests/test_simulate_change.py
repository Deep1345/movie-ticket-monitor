"""The simulate_change management command."""

from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from alerts.models import ChangeEvent, Notification
from catalog.models import Showtime
from catalog.tests.factories import ShowtimeFactory, TheatreFactory
from watchlists.models import EventType
from watchlists.tests.factories import SubscriptionFactory

pytestmark = pytest.mark.django_db
Status = Showtime.Status


def run(*args):
    out = StringIO()
    call_command("simulate_change", *args, stdout=out)
    return out.getvalue()


def test_sell_out_picks_a_bookable_show_and_alerts():
    show = ShowtimeFactory()
    ShowtimeFactory(theatre=show.theatre, status=Status.CANCELLED)  # can't be picked
    SubscriptionFactory(city=show.theatre.city)

    output = run("--type", "sell_out", "--city", show.theatre.city.slug)

    show.refresh_from_db()
    assert show.status == Status.SOLD_OUT
    assert ChangeEvent.objects.get().type == EventType.SOLD_OUT
    assert Notification.objects.count() == 1
    assert "1 notification(s) created" in output


def test_restock_a_chosen_show():
    show = ShowtimeFactory(status=Status.SOLD_OUT, seats_left=0)
    run("--type", "restock", "--city", show.theatre.city.slug, "--showtime", str(show.id))
    show.refresh_from_db()
    assert show.status == Status.AVAILABLE
    assert show.seats_left > 0


def test_new_showtime_creates_a_simulated_show():
    theatre = TheatreFactory()
    ShowtimeFactory(theatre=theatre)  # so there is a movie to pick
    output = run("--type", "new_showtime", "--city", theatre.city.slug, "--seed", "1")
    assert Showtime.objects.filter(source="simulated").count() == 1
    assert "New showtime" in output


def test_a_repeat_within_the_cooldown_says_no_alert():
    show = ShowtimeFactory()
    slug, show_id = show.theatre.city.slug, str(show.id)
    run("--type", "cancel", "--city", slug, "--showtime", show_id)
    output = run("--type", "cancel", "--city", slug, "--showtime", show_id)
    assert "No alert" in output


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--type", "cancel", "--city", "atlantis"], "No city"),
        (["--type", "restock", "--city", "{city}"], "No upcoming sold out"),
        (["--type", "cancel", "--city", "{city}", "--showtime", "999999"], "No showtime"),
        (["--type", "new_showtime", "--city", "{city}", "--showtime", "1"], "can't be used"),
    ],
)
def test_helpful_errors(args, message):
    show = ShowtimeFactory()
    args = [arg.replace("{city}", show.theatre.city.slug) for arg in args]
    with pytest.raises(CommandError, match=message):
        run(*args)

"""Make one change to a showtime, as a ticketing provider would, and see who gets alerted.

Usage:
    python manage.py simulate_change --type new_showtime --city chennai
    python manage.py simulate_change --type new_showtime --city chennai --movie 3
    python manage.py simulate_change --type sell_out --city chennai
    python manage.py simulate_change --type restock --city chennai          # a sold-out show
    python manage.py simulate_change --type cancel --city chennai --showtime 1234

Without --showtime, a suitable upcoming show in the city is picked at random (--seed makes the
pick repeatable). For example, restock picks a sold-out show.

This command contains no alert logic. It only builds the new state of a showtime and hands it to
alerts.services.record_change(), exactly as the provider sync will on Day 18. So whatever this
command shows is what real changes will do.
"""

import random
import uuid
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from alerts.services import ShowtimeData, record_change
from catalog.models import City, Movie, Showtime, Theatre
from core.logging import bind_request_id, new_request_id

Status = Showtime.Status

# Showtimes this command creates are marked with this source, so they're easy to find (and
# seed_data --reset, which only touches source="seed", leaves them alone).
SOURCE = "simulated"

# For each --type: which shows can be picked, and the new values to give the picked show.
CHANGES = {
    "sell_out": {
        "label": "Sold out",
        "pick_from": [Status.AVAILABLE, Status.FILLING_FAST],
    },
    "restock": {
        "label": "Seats released",
        "pick_from": [Status.SOLD_OUT],
    },
    "cancel": {
        "label": "Cancelled",
        "pick_from": [Status.AVAILABLE, Status.FILLING_FAST, Status.SOLD_OUT],
    },
}


class Command(BaseCommand):
    help = "Simulate one showtime change and create the alerts it causes."

    def add_arguments(self, parser):
        parser.add_argument(
            "--type",
            required=True,
            choices=["new_showtime", "restock", "sell_out", "cancel"],
            help="What happens.",
        )
        parser.add_argument("--city", required=True, help="City slug, e.g. chennai.")
        parser.add_argument(
            "--showtime", type=int, help="Change this showtime id (not new_showtime)."
        )
        parser.add_argument(
            "--movie", type=int, help="new_showtime only: the movie id to schedule."
        )
        parser.add_argument("--seed", type=int, help="Random seed, for a repeatable pick.")

    def handle(self, *args, **options):
        rng = random.Random(options["seed"])
        city = City.objects.filter(slug=options["city"]).first()
        if city is None:
            raise CommandError(f"No city with slug {options['city']!r}.")

        if options["type"] == "new_showtime":
            if options["showtime"]:
                raise CommandError("--showtime can't be used with new_showtime.")
            label, data = "New showtime", self.new_showtime(rng, city, options["movie"])
        else:
            if options["movie"]:
                raise CommandError("--movie only works with new_showtime.")
            change = CHANGES[options["type"]]
            showtime = self.pick_showtime(rng, city, change["pick_from"], options["showtime"])
            label, data = change["label"], self.changed(rng, showtime, options["type"])

        # Like a web request, the command gets its own id, stamped on every log line it causes.
        # Search the logs for it to follow this change (core/logging.py).
        with bind_request_id(new_request_id("cmd")) as log_id:
            result = record_change(data)
        self.report(label, result)
        self.stdout.write(f"Log id: {log_id}")

    # --- Building the new state -------------------------------------------------------------------

    def pick_showtime(self, rng, city, statuses, showtime_id):
        """The show to change: the one asked for, or a random upcoming one in a suitable status."""
        shows = Showtime.objects.filter(theatre__city=city).select_related("movie", "theatre")
        if showtime_id:
            showtime = shows.filter(pk=showtime_id).first()
            if showtime is None:
                raise CommandError(f"No showtime {showtime_id} in {city.name}.")
            return showtime

        candidates = list(
            shows.filter(start_time__gte=timezone.now(), status__in=statuses).order_by("id")
        )
        if not candidates:
            wanted = " or ".join(Status(s).label.lower() for s in statuses)
            raise CommandError(f"No upcoming {wanted} show in {city.name} to change.")
        return rng.choice(candidates)

    def changed(self, rng, showtime, change_type):
        """The showtime's data after the change."""
        if change_type == "sell_out":
            return ShowtimeData.from_showtime(showtime, status=Status.SOLD_OUT, seats_left=0)
        if change_type == "restock":
            # A few tickets came back (cancelled bookings, released blocks).
            return ShowtimeData.from_showtime(
                showtime, status=Status.AVAILABLE, seats_left=rng.randint(8, 40)
            )
        return ShowtimeData.from_showtime(showtime, status=Status.CANCELLED)

    def new_showtime(self, rng, city, movie_id):
        """A brand-new show: a random theatre in the city, in the next few days, in the evening."""
        theatres = list(Theatre.objects.filter(city=city).order_by("id"))
        if not theatres:
            raise CommandError(f"{city.name} has no theatres.")
        if movie_id:
            movie = Movie.objects.filter(pk=movie_id).first()
            if movie is None:
                raise CommandError(f"No movie with id {movie_id}.")
        else:
            movie = rng.choice(list(Movie.objects.order_by("id")))

        day = timezone.localdate() + timedelta(days=rng.randint(1, 6))
        start = datetime.combine(
            day,
            time(rng.randint(10, 22), rng.choice([0, 15, 30, 45])),
            tzinfo=timezone.get_current_timezone(),
        )
        return ShowtimeData(
            source=SOURCE,
            external_id=f"sim-{uuid.uuid4().hex[:12]}",
            movie_id=movie.id,
            theatre_id=rng.choice(theatres).id,
            start_time=start,
            format=rng.choice(Showtime.Format.values),
            language=movie.language,
            price=Decimal(rng.randrange(180, 460, 10)),
            status=Status.AVAILABLE,
            seats_left=rng.randint(80, 220),
        )

    # --- Output -----------------------------------------------------------------------------------

    def report(self, label, result):
        show = result.showtime
        when = timezone.localtime(show.start_time).strftime("%a %d %b, %-I:%M %p")
        when = when.replace("AM", "am").replace("PM", "pm")  # "Thu 24 Dec, 7:05 pm", like alerts
        self.stdout.write(
            f"{label}: {show.movie.title} · {show.theatre.name} · {when} "
            f"({show.get_format_display()}, showtime {show.id}, now {show.get_status_display()})"
        )
        if not result.events:
            self.stdout.write(
                "No alert: nothing alert-worthy changed, or the same alert went out in the last "
                "10 minutes."
            )
            return
        for event in result.events:
            self.stdout.write(f"  event {event.get_type_display()!r} (id {event.id})")
        self.stdout.write(self.style.SUCCESS(f"{result.notifications} notification(s) created."))

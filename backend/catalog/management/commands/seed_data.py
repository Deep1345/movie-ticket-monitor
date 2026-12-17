"""Fill the catalogue with fake but realistic data for development.

Usage:
    python manage.py seed_data                  # first time
    python manage.py seed_data --reset          # delete old seed data and create it again
    python manage.py seed_data --reset --seed 7 # a different, but still repeatable, data set

Same seed + same day = exactly the same data. Every row gets source="seed", so --reset only deletes
rows this command created and never touches data from the admin or a real provider.
"""

import random
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from catalog.models import City, Movie, Showtime, Theatre

SOURCE = "seed"
DAYS_AHEAD = 7

# (name, slug, areas). The areas are real neighbourhoods; the theatre names below are made up.
CITIES = [
    ("Bengaluru", "bengaluru", ["Koramangala", "Indiranagar", "Whitefield", "Jayanagar"]),
    ("Mumbai", "mumbai", ["Andheri", "Bandra", "Powai", "Lower Parel"]),
    ("Delhi", "delhi", ["Saket", "Connaught Place", "Dwarka", "Rajouri Garden"]),
    ("Chennai", "chennai", ["T. Nagar", "Velachery", "Anna Nagar", "Adyar"]),
    ("Hyderabad", "hyderabad", ["Banjara Hills", "Gachibowli", "Kukatpally", "Ameerpet"]),
]

# Fictional movies, so the data never pretends to be real: (title, language, certificate, minutes).
MOVIES = [
    ("The Monsoon Letter", "Hindi", "UA", 142),
    ("Kaveri Nights", "Kannada", "UA", 151),
    ("Chennai Express Lane", "Tamil", "U", 128),
    ("Deccan Thunder", "Telugu", "A", 165),
    ("Marine Drive Diaries", "Hindi", "U", 119),
    ("The Last Ferry", "Malayalam", "UA", 137),
    ("Silk Route Heist", "Hindi", "UA", 148),
    ("Coromandel Coast", "Tamil", "UA", 156),
    ("Pixel Warriors", "English", "U", 104),
    ("Red Earth", "Telugu", "A", 171),
    ("Garden City Blues", "Kannada", "U", 112),
    ("Midnight in Old Delhi", "Hindi", "A", 133),
]

THEATRE_BRANDS = [
    "Galaxy Cinemas",
    "StarView",
    "Cineplex One",
    "Moonlight",
    "Royal Talkies",
    "Aurora",
]

# Fixed show start times (Indian local time).
SHOW_SLOTS = [time(10, 0), time(13, 15), time(16, 30), time(19, 45), time(22, 30)]

# How often each format appears, and its base ticket price in rupees.
FORMATS = [
    Showtime.Format.TWO_D,
    Showtime.Format.THREE_D,
    Showtime.Format.IMAX_2D,
    Showtime.Format.FOUR_DX,
]
FORMAT_WEIGHTS = [70, 15, 10, 5]
BASE_PRICE = {
    Showtime.Format.TWO_D: 180,
    Showtime.Format.THREE_D: 250,
    Showtime.Format.IMAX_2D: 400,
    Showtime.Format.FOUR_DX: 550,
}

MOVIES_PER_THEATRE = 4


class Command(BaseCommand):
    help = "Create deterministic synthetic catalogue data (cities, movies, theatres, showtimes)."

    def add_arguments(self, parser):
        """Declare the command-line options. Django uses argparse under the hood."""
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Delete existing seed data (source='seed') before creating it again.",
        )
        parser.add_argument(
            "--seed",
            type=int,
            default=42,
            help="Random seed. The same seed always produces the same data (default: 42).",
        )

    def handle(self, *args, **options):
        """Entry point: Django calls this when you run `manage.py seed_data`."""
        # Our own random generator. Using random.Random(seed) instead of the global `random`
        # module means nothing else in the program can disturb the sequence of numbers.
        rng = random.Random(options["seed"])

        # atomic(): either everything below is saved, or (on any error) nothing is.
        with transaction.atomic():
            if options["reset"]:
                self.delete_seed_data()
            elif City.objects.filter(source=SOURCE).exists():
                raise CommandError(
                    "Seed data already exists. Run again with --reset to recreate it."
                )

            cities = self.create_cities()
            movies = self.create_movies(rng)
            theatres = self.create_theatres(cities)
            showtimes = self.create_showtimes(rng, theatres, movies)

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(cities)} cities, {len(movies)} movies, {len(theatres)} theatres "
                f"and {len(showtimes)} showtimes (seed={options['seed']})."
            )
        )

    def delete_seed_data(self):
        """Delete seed rows children-first, because Theatre.city uses on_delete=PROTECT."""
        Showtime.objects.filter(source=SOURCE).delete()
        Theatre.objects.filter(source=SOURCE).delete()
        Movie.objects.filter(source=SOURCE).delete()
        City.objects.filter(source=SOURCE).delete()

    def create_cities(self):
        """Create the five cities. bulk_create inserts them all in one query."""
        cities = [
            City(source=SOURCE, external_id=f"city-{slug}", name=name, slug=slug)
            for name, slug, _areas in CITIES
        ]
        return City.objects.bulk_create(cities)

    def create_movies(self, rng):
        """Create the twelve movies, each released some time in the last two months."""
        today = timezone.localdate()
        movies = [
            Movie(
                source=SOURCE,
                external_id=f"movie-{index:02d}",
                title=title,
                language=language,
                certificate=certificate,
                runtime_minutes=minutes,
                release_date=today - timedelta(days=rng.randint(0, 60)),
            )
            for index, (title, language, certificate, minutes) in enumerate(MOVIES, start=1)
        ]
        return Movie.objects.bulk_create(movies)

    def create_theatres(self, cities):
        """Create six theatres per city (30 in total), spread across the city's areas."""
        areas_by_slug = {slug: areas for _name, slug, areas in CITIES}
        theatres = []
        for city in cities:
            areas = areas_by_slug[city.slug]
            for index, brand in enumerate(THEATRE_BRANDS):
                # Cycle through the areas: theatre 0 -> area 0, ..., theatre 4 -> area 0 again.
                area = areas[index % len(areas)]
                theatres.append(
                    Theatre(
                        source=SOURCE,
                        external_id=f"theatre-{city.slug}-{index + 1}",
                        city=city,
                        name=f"{brand} {area}",
                        area=area,
                    )
                )
        return Theatre.objects.bulk_create(theatres)

    def create_showtimes(self, rng, theatres, movies):
        """Create showtimes for the next DAYS_AHEAD days.

        Each theatre plays MOVIES_PER_THEATRE movies. Each movie gets two of the day's time slots.
        """
        today = timezone.localdate()
        # The time zone from settings.TIME_ZONE (Asia/Kolkata), so "10:00" means 10 a.m. in India.
        local_tz = timezone.get_current_timezone()
        showtimes = []

        for theatre in theatres:
            for movie in rng.sample(movies, MOVIES_PER_THEATRE):
                for day_offset in range(DAYS_AHEAD):
                    show_date = today + timedelta(days=day_offset)
                    for slot in sorted(rng.sample(SHOW_SLOTS, 2)):
                        start_time = datetime.combine(show_date, slot, tzinfo=local_tz)
                        showtimes.append(self.build_showtime(rng, theatre, movie, start_time))

        # batch_size keeps each INSERT statement to a reasonable size.
        return Showtime.objects.bulk_create(showtimes, batch_size=500)

    def build_showtime(self, rng, theatre, movie, start_time):
        """Build (but don't save) one Showtime with random format, price, language and seats."""
        show_format = rng.choices(FORMATS, weights=FORMAT_WEIGHTS)[0]
        # Prices vary a little around the format's base price, in steps of 10 rupees.
        price = Decimal(BASE_PRICE[show_format] + rng.randrange(0, 60, 10))

        # Sometimes a non-Hindi film is shown dubbed in Hindi.
        language = movie.language
        if movie.language != "Hindi" and rng.random() < 0.2:
            language = "Hindi"

        seats_left = rng.randint(0, 200)
        if rng.random() < 0.02:
            status = Showtime.Status.CANCELLED
        elif seats_left == 0:
            status = Showtime.Status.SOLD_OUT
        elif seats_left < 30:
            status = Showtime.Status.FILLING_FAST
        else:
            status = Showtime.Status.AVAILABLE

        return Showtime(
            source=SOURCE,
            # Built from stable parts, so the same show always gets the same ID.
            external_id=f"show-{theatre.external_id}-{movie.external_id}-{start_time:%Y%m%d%H%M}",
            movie=movie,
            theatre=theatre,
            start_time=start_time,
            format=show_format,
            language=language,
            price=price,
            status=status,
            seats_left=seats_left,
        )

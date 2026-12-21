"""Fill the catalogue with realistic data for development.

Usage:
    python manage.py seed_data                  # first time
    python manage.py seed_data --reset          # refresh: new showtimes, catalogue updated in place
    python manage.py seed_data --reset --seed 7 # a different, but still repeatable, data set

What is real and what is made up:
- REAL: the cities, the cinema names and their areas (from District/Paytm listings, Dec 2026),
  the cinemas' map coordinates (looked up once on OpenStreetMap), the films with their languages
  and release dates (Indian releases running in Dec 2026), and their posters (links to TMDB).
- MADE UP: every showtime, price, format and seat count. The site says "Synthetic data".
- Runtime and certificate are confirmed for some films only; the rest are estimates, marked below.

Same seed + same day = exactly the same data. Every row gets source="seed", so --reset only touches
rows this command created and never data from the admin or a real provider.

How --reset refreshes without breaking users' watchlists: cities, movies and theatres are matched by
their stable (source, external_id), e.g. "movie-01", and *updated in place*, so their database ids
never change and watchlists that point at them stay valid. Only the showtimes are deleted and
created again.
"""

import math
import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import ProtectedError
from django.utils import timezone

from catalog.cache import bump_catalog_version
from catalog.models import City, Movie, Showtime, Theatre

SOURCE = "seed"
DAYS_AHEAD = 7


# --- Real data -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Film:
    """A real film. `popularity` (1-5) decides how many shows it gets; `big` films also get
    premium formats (3D, IMAX, 4DX). `confirmed` = runtime and certificate checked in the news;
    False means those two are estimates (title, language and release date are always real)."""

    title: str
    language: str
    certificate: str
    runtime_minutes: int
    release_date: date
    popularity: int
    big: bool = False
    confirmed: bool = False
    poster: str = ""  # the TMDB image file name; "" = no poster found (the UI draws its own)


# Posters are TMDB (themoviedb.org) images, linked rather than copied into this project.
# w342 = 342 pixels wide: sharp enough for our cards, small enough to load quickly.
POSTER_BASE_URL = "https://image.tmdb.org/t/p/w342/"

FILMS = [
    # Confirmed runtime and certificate (CBFC reports, Dec 2026). U/A 13+ and 16+ are stored as UA.
    Film(
        "Avengers: Doomsday",
        "English",
        "UA",
        149,
        date(2026, 12, 17),
        5,
        big=True,
        confirmed=True,
        poster="jzPwsojjFStf5lR5Nm07w2hH56G",
    ),
    Film(
        "Dune: Part Three",
        "English",
        "UA",
        150,
        date(2026, 12, 18),
        4,
        big=True,
        confirmed=True,
        poster="q2oFnkbhYsDKsYMMl8PyGOAPfjY",
    ),
    Film(
        "King",
        "Hindi",
        "UA",
        198,
        date(2026, 12, 24),
        5,
        big=True,
        confirmed=True,
        poster="mCeqj456ZX9ylpdgOfUAdffF8xM",
    ),
    # Runtime and certificate are ESTIMATES for these.
    Film(
        "Ramayana: Part 1",
        "Hindi",
        "UA",
        165,
        date(2026, 11, 5),
        3,
        big=True,
        poster="6Ly3oq7xwK1jeh13YMWbhkv9UCm",
    ),
    Film(
        "Jailer 2", "Tamil", "UA", 165, date(2026, 10, 15), 2, poster="nRNs54NHgAaJgW5YmCTt6frTFOe"
    ),
    Film("Train", "Tamil", "UA", 140, date(2026, 12, 4), 2, poster="kdR0jx7i8AmRn3UijWLb9j7osi2"),
    Film(
        "Vrushakarma",
        "Telugu",
        "UA",
        150,
        date(2026, 12, 4),
        3,
        poster="amNYQ0qy5NNn29ZRXdy9RdwIp1G",
    ),
    # TMDB lists March 2027 for King 100; Indian trade press (Dec 2026) confirms 24 December.
    Film(
        "King 100",
        "Telugu",
        "UA",
        155,
        date(2026, 12, 24),
        4,
        poster="7EnXsmIxf4vpyPxJudbviZMq3wL",
    ),
    Film(
        "Athimanoharam",
        "Malayalam",
        "UA",
        145,
        date(2026, 12, 24),
        3,
        poster="7pu7DK7X1RxwimDee5dNPB2TMrV",
    ),
    Film(
        "Mr. Bhaarath",
        "Tamil",
        "UA",
        140,
        date(2026, 12, 11),
        2,
        poster="dtCv7ukIeiein6GKpIVjSzn6qA5",
    ),
    Film(
        "Mayan: Chapter-1",
        "Malayalam",
        "UA",
        150,
        date(2026, 12, 3),
        1,
        poster="fuJCtKp5eoNNJR00mzrxKXVAOFZ",
    ),
]


@dataclass(frozen=True)
class CityInfo:
    """A city, its main local language, how much each language is watched there (weights),
    a price premium in rupees, and six real cinemas as (name, area, latitude, longitude).

    The coordinates were looked up once on OpenStreetMap (Nominatim) and copied here, so seeding
    never calls the internet. They point at the mall or cinema building, except INOX Prism Mall,
    which OpenStreetMap only knows as "Prism road" (so that pin is a street away at most)."""

    name: str
    slug: str
    main_language: str
    language_weights: dict
    price_premium: int
    cinemas: list


CITIES = [
    CityInfo(
        "Bengaluru",
        "bengaluru",
        "Kannada",
        {"English": 3, "Hindi": 3, "Telugu": 2, "Tamil": 2, "Malayalam": 1.5},
        20,
        [
            ("INOX Garuda Mall", "Magrath Road", 12.97003, 77.60967),
            ("INOX Mantri Square", "Malleshwaram", 13.00764, 77.56402),
            ("PVR Superplex Forum Mall", "Kanakapura Road", 12.88797, 77.56289),
            ("Cinepolis Royal Meenakshi Mall", "Bannerghatta Road", 12.87568, 77.59558),
            ("PVR Orion Uptown", "Old Madras Road", 13.05552, 77.76371),
            ("INOX Central Mantri Junction", "JP Nagar", 12.91635, 77.59235),
        ],
    ),
    CityInfo(
        "Mumbai",
        "mumbai",
        "Hindi",
        {"Hindi": 5, "English": 3, "Telugu": 0.5, "Tamil": 0.5, "Malayalam": 0.5},
        40,
        [
            ("PVR ICON Phoenix Palladium", "Lower Parel", 18.99467, 72.82431),
            ("Cinepolis Fun Republic Mall", "Andheri West", 19.13483, 72.83288),
            ("INOX R City", "Ghatkopar West", 19.09974, 72.91566),
            ("PVR Dynamix", "Juhu", 19.11474, 72.82750),
            ("PVR Market City", "Kurla West", 19.08628, 72.88922),
            ("INOX Raghuleela Mega Mall", "Kandivali West", 19.21332, 72.84914),
        ],
    ),
    CityInfo(
        "Delhi",
        "delhi",
        "Hindi",
        {"Hindi": 5, "English": 3, "Telugu": 0.5, "Tamil": 0.5, "Malayalam": 0.5},
        40,
        [
            ("PVR Select City Walk", "Saket", 28.52796, 77.21949),
            ("PVR Anupam", "Saket", 28.52330, 77.20756),
            ("PVR Promenade", "Vasant Kunj", 28.54279, 77.15573),
            ("INOX Paras", "Nehru Place", 28.54711, 77.25170),
            ("INOX Insignia Epicuria", "Nehru Place", 28.55131, 77.25156),
            ("INOX Vishal Mall", "Rajouri Garden", 28.65098, 77.12061),
        ],
    ),
    CityInfo(
        "Chennai",
        "chennai",
        "Tamil",
        {"Tamil": 5, "English": 3, "Telugu": 1, "Hindi": 1, "Malayalam": 1},
        10,
        [
            ("PVR Sathyam", "Royapettah", 13.05634, 80.25869),
            ("PVR Palazzo, The Nexus Vijaya Mall", "Vadapalani", 13.05072, 80.20959),
            ("PVR Grand Galada Mall", "Pallavaram", 12.97856, 80.16167),
            ("INOX Phoenix Market City", "Velachery", 12.99113, 80.21596),
            ("INOX National", "Virugambakkam", 13.04702, 80.19038),
            ("AGS Cinemas", "T. Nagar", 13.04748, 80.24505),
        ],
    ),
    CityInfo(
        "Hyderabad",
        "hyderabad",
        "Telugu",
        {"Telugu": 5, "English": 3, "Hindi": 2, "Tamil": 1, "Malayalam": 0.5},
        20,
        [
            ("PVR Superplex Inorbit", "Cyberabad", 17.43455, 78.38670),
            ("PVR Atrium Mall", "Gachibowli", 17.44621, 78.36387),
            ("PVR Panjagutta Central Mall", "Panjagutta", 17.42651, 78.45311),
            ("INOX GVK One", "Banjara Hills", 17.41921, 78.44851),
            ("INOX Prism Mall", "Gachibowli", 17.42105, 78.32958),
            ("Cinepolis Lulu Mall", "Kukatpally", 17.49010, 78.39286),
        ],
    ),
    CityInfo(
        "Ahmedabad",
        "ahmedabad",
        # Gujarati isn't among our films' languages, so no show is "dubbed into" it (see below).
        "Gujarati",
        {"Hindi": 5, "English": 3, "Telugu": 1, "Tamil": 0.5, "Malayalam": 0.5},
        10,
        [
            ("PVR Acropolis", "Thaltej", 23.04895, 72.51599),
            ("PVR Palladium Mall", "Thaltej", 23.05812, 72.52088),
            ("Cinepolis Nexus Ahmedabad One", "Vastrapur", 23.03982, 72.53198),
            ("INOX Himalaya Mall", "Drive-In Road", 23.04681, 72.53096),
            ("PVR Motera, 4D Square Mall", "Motera", 23.10299, 72.59579),
            ("PVR Arved Transcube", "Ranip", 23.06796, 72.57606),
        ],
    ),
]


# --- Scheduling rules (all made up, but shaped like a real multiplex) ----------------------------

FILMS_PER_THEATRE = 6  # each theatre plays 6 of the films this week
SHOWS_PER_DAY = (10, 15)  # each theatre runs between 10 and 15 shows a day
SCREENS = (3, 4)  # start with 3 screens, open a 4th if 3 can't reach the day's target
FIRST_SHOW = time(9, 0)
LAST_SHOW_STARTS_BY = time(23, 0)
TURNAROUND_MINUTES = 25  # ads, trailers and cleaning between two shows on one screen
DUB_CHANCE = 0.25  # a film not in the city's main language is sometimes shown dubbed into it

# 2D, 3D, IMAX and 4DX for big releases; everything else is 2D only.
BIG_FILM_FORMATS = [
    Showtime.Format.TWO_D,
    Showtime.Format.THREE_D,
    Showtime.Format.IMAX_2D,
    Showtime.Format.FOUR_DX,
]
BIG_FILM_FORMAT_WEIGHTS = [55, 20, 15, 10]
BASE_PRICE = {
    Showtime.Format.TWO_D: 180,
    Showtime.Format.THREE_D: 250,
    Showtime.Format.IMAX_2D: 400,
    Showtime.Format.FOUR_DX: 550,
}
EVENING_FROM = time(18, 0)
EVENING_PREMIUM = 40


class Command(BaseCommand):
    help = "Create repeatable catalogue data: real cities, cinemas and films; made-up showtimes."

    def add_arguments(self, parser):
        """Declare the command-line options. Django uses argparse under the hood."""
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Refresh seed data: replace the showtimes, update the catalogue in place.",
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
                # Nothing outside the catalogue points at a showtime yet, so they are simply
                # replaced. (From Day 10, alerts point at showtimes; ingestion updates in place.)
                Showtime.objects.filter(source=SOURCE).delete()
            elif City.objects.filter(source=SOURCE).exists():
                raise CommandError(
                    "Seed data already exists. Run again with --reset to recreate it."
                )

            cities = self.save_cities()
            movies = self.save_movies()
            theatres = self.save_theatres(cities)
            self.remove_old_rows(cities, movies, theatres)
            showtimes = self.create_showtimes(rng, theatres, movies)
            # bulk_create and upserts skip Django's signals, so the cached catalogue pages
            # must be invalidated by hand (see catalog/cache.py), after the commit.
            transaction.on_commit(bump_catalog_version)

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(cities)} cities, {len(movies)} movies, {len(theatres)} theatres "
                f"and {len(showtimes)} showtimes (seed={options['seed']})."
            )
        )

    # --- Catalogue -------------------------------------------------------------------------------

    def upsert(self, model, rows, update_fields):
        """Insert rows, or update the existing row with the same (source, external_id). One query.

        This is an "upsert" (update or insert). In SQL it is
            INSERT ... ON CONFLICT (source, external_id) DO UPDATE SET <update_fields>
        It relies on the unique constraint every catalogue model has on (source, external_id)
        (see ProviderRecord in catalog/models.py). On PostgreSQL, Django fills in each object's
        id afterwards, whether the row was inserted or updated.
        """
        return model.objects.bulk_create(
            rows,
            update_conflicts=True,
            unique_fields=["source", "external_id"],
            update_fields=[*update_fields, "updated_at"],
        )

    def remove_old_rows(self, cities, movies, theatres):
        """Delete seed rows that are no longer in the lists above (e.g. a film was removed).

        Children first, because a theatre's city uses PROTECT. If a user's watchlist still points
        at a row (also PROTECT), stop with a clear message instead of deleting their data.
        """
        for model, kept in ((Theatre, theatres), (Movie, movies), (City, cities)):
            old = model.objects.filter(source=SOURCE).exclude(id__in=[row.id for row in kept])
            try:
                old.delete()
            except ProtectedError as error:
                names = ", ".join(sorted({str(obj) for obj in error.protected_objects})[:5])
                what = model._meta.verbose_name_plural
                raise CommandError(
                    f"Can't remove old seed {what}: still used by {names}."
                ) from error

    def save_cities(self):
        """Create or update the seed cities (CITIES)."""
        cities = [
            City(source=SOURCE, external_id=f"city-{info.slug}", name=info.name, slug=info.slug)
            for info in CITIES
        ]
        return self.upsert(City, cities, ["name", "slug"])

    def save_movies(self):
        """Create or update the films from FILMS, with their real release dates."""
        movies = [
            Movie(
                source=SOURCE,
                external_id=f"movie-{index:02d}",
                title=film.title,
                language=film.language,
                certificate=film.certificate,
                runtime_minutes=film.runtime_minutes,
                release_date=film.release_date,
                poster_url=f"{POSTER_BASE_URL}{film.poster}.jpg" if film.poster else "",
            )
            for index, film in enumerate(FILMS, start=1)
        ]
        return self.upsert(
            Movie,
            movies,
            ["title", "language", "certificate", "runtime_minutes", "release_date", "poster_url"],
        )

    def save_theatres(self, cities):
        """Create or update each city's six real cinemas (30), with their map coordinates."""
        info_by_slug = {info.slug: info for info in CITIES}
        theatres = [
            Theatre(
                source=SOURCE,
                external_id=f"theatre-{city.slug}-{number}",
                city=city,
                name=name,
                area=area,
                latitude=latitude,
                longitude=longitude,
            )
            for city in cities
            for number, (name, area, latitude, longitude) in enumerate(
                info_by_slug[city.slug].cinemas, start=1
            )
        ]
        return self.upsert(Theatre, theatres, ["city", "name", "area", "latitude", "longitude"])

    # --- Showtimes -------------------------------------------------------------------------------

    def create_showtimes(self, rng, theatres, movies):
        """Create every theatre's timetable for the next DAYS_AHEAD days."""
        film_by_title = {film.title: film for film in FILMS}
        info_by_slug = {info.slug: info for info in CITIES}
        today = timezone.localdate()
        showtimes = []

        for theatre in theatres:
            city = info_by_slug[theatre.city.slug]

            def weight(movie, city=city):
                """How much this city wants this film: local language x how big the film is."""
                film = film_by_title[movie.title]
                return city.language_weights.get(movie.language, 0.5) * film.popularity

            playing = self.pick_weighted(rng, movies, weight, FILMS_PER_THEATRE)
            for day_offset in range(DAYS_AHEAD):
                day = today + timedelta(days=day_offset)
                # Only films already released on that day: a film opening on the 24th gets
                # shows from the 24th. If none of this theatre's picks are out yet, use any
                # released film.
                released = [m for m in playing if m.release_date <= day] or [
                    m for m in movies if m.release_date <= day
                ]
                for screen, start, movie in self.day_schedule(rng, day, released, weight):
                    showtimes.append(
                        self.build_showtime(rng, city, theatre, screen, movie, start, film_by_title)
                    )

        # batch_size keeps each INSERT statement to a reasonable size.
        return Showtime.objects.bulk_create(showtimes, batch_size=500)

    def pick_weighted(self, rng, items, weight, count):
        """Choose `count` different items; heavier items are more likely to be chosen."""
        remaining = list(items)
        chosen = []
        while remaining and len(chosen) < count:
            item = rng.choices(remaining, weights=[weight(i) for i in remaining])[0]
            chosen.append(item)
            remaining.remove(item)
        return chosen

    def day_schedule(self, rng, day, movies, weight):
        """One theatre's shows for one day, as (screen number, start time, movie).

        Each screen runs films back to back from the morning: a show's end + turnaround = the next
        show's start. So shows on one screen never overlap, and long films (King, 3h18m) leave
        room for fewer shows. Screens are added until the day's target is reachable, then random
        shows are dropped down to the target (real timetables have gaps too).
        """
        target = rng.randint(*SHOWS_PER_DAY)
        local_tz = timezone.get_current_timezone()
        last_start = datetime.combine(day, LAST_SHOW_STARTS_BY, tzinfo=local_tz)
        shows = []

        for screen in range(1, SCREENS[1] + 1):
            if screen > SCREENS[0] and len(shows) >= target:
                break  # 3 screens are enough today
            # Stagger the first show per screen: 9:00, 9:15, ... 10:00.
            start = datetime.combine(day, FIRST_SHOW, tzinfo=local_tz) + timedelta(
                minutes=15 * rng.randint(0, 4)
            )
            while start <= last_start:
                movie = rng.choices(movies, weights=[weight(m) for m in movies])[0]
                shows.append((screen, start, movie))
                start = self.next_start(start, movie.runtime_minutes)

        # Keep a random selection of `target` shows, then put them in time order.
        shows = rng.sample(shows, min(target, len(shows)))
        return sorted(shows, key=lambda show: (show[1], show[0]))

    def next_start(self, start, runtime_minutes):
        """When the screen is free again: after the film and the turnaround, on a 5-minute mark."""
        free_at = start + timedelta(minutes=runtime_minutes + TURNAROUND_MINUTES)
        # e.g. free at 14:32 -> next show at 14:35. (Start times are always whole minutes.)
        round_up = math.ceil(free_at.minute / 5) * 5 - free_at.minute
        return free_at + timedelta(minutes=round_up)

    def build_showtime(self, rng, city, theatre, screen, movie, start_time, film_by_title):
        """Build (but don't save) one Showtime with a made-up format, price, language and seats."""
        film = film_by_title[movie.title]
        if film.big:
            show_format = rng.choices(BIG_FILM_FORMATS, weights=BIG_FILM_FORMAT_WEIGHTS)[0]
        else:
            show_format = Showtime.Format.TWO_D

        # Price: format + city + evening premium, varying in steps of 10 rupees.
        price = BASE_PRICE[show_format] + city.price_premium + rng.randrange(0, 60, 10)
        if start_time.time() >= EVENING_FROM:  # local (Indian) wall-clock time
            price += EVENING_PREMIUM

        # Some shows are dubbed into the city's main language (e.g. Avengers in Tamil in Chennai).
        language = movie.language
        if movie.language != city.main_language and rng.random() < DUB_CHANCE:
            if city.main_language in city.language_weights:
                language = city.main_language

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
            external_id=f"show-{theatre.external_id}-s{screen}-{start_time:%Y%m%d%H%M}",
            movie=movie,
            theatre=theatre,
            start_time=start_time,
            format=show_format,
            language=language,
            price=Decimal(price),
            status=status,
            seats_left=seats_left,
            screen_name=f"Screen {screen}",
        )

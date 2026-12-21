"""Tests for the `seed_data` management command."""

from collections import defaultdict
from datetime import timedelta
from io import StringIO
from itertools import pairwise

import pytest
from django.core.management import CommandError, call_command
from django.db.models import Count, F
from django.db.models.functions import TruncDate

from catalog.management.commands.seed_data import CITIES, FILMS
from catalog.models import City, Movie, Showtime, Theatre
from catalog.tests.factories import CityFactory, MovieFactory
from watchlists.tests.factories import SubscriptionFactory

# Taken from the seed's own lists, so adding a city or cinema doesn't mean editing these tests.
NUM_CITIES = len(CITIES)
NUM_THEATRES = sum(len(city.cinemas) for city in CITIES)

pytestmark = pytest.mark.django_db


def run_seed(*args):
    """Run `manage.py seed_data <args>` from Python, hiding its output. Returns the output text."""
    output = StringIO()
    call_command("seed_data", *args, stdout=output)
    return output.getvalue()


def snapshot():
    """Everything the seed created, as plain values, ignoring database IDs and timestamps.

    Database IDs keep counting up after a reset and updated_at is "now", so those always differ.
    If two snapshots are equal, the two runs created the same data.
    """
    return {
        "cities": list(
            City.objects.order_by("external_id").values_list("external_id", "name", "slug")
        ),
        "movies": list(
            Movie.objects.order_by("external_id").values_list(
                "external_id", "title", "language", "certificate", "runtime_minutes", "release_date"
            )
        ),
        "theatres": list(
            Theatre.objects.order_by("external_id").values_list(
                "external_id", "name", "area", "city__slug"
            )
        ),
        "showtimes": list(
            Showtime.objects.order_by("external_id").values_list(
                "external_id",
                "movie__external_id",
                "theatre__external_id",
                "start_time",
                "format",
                "language",
                "price",
                "status",
                "seats_left",
                "screen_name",
            )
        ),
    }


def test_seed_creates_the_expected_amount_of_data():
    output = run_seed("--seed", "42")

    assert City.objects.count() == NUM_CITIES
    assert Movie.objects.count() == len(FILMS)
    assert Theatre.objects.count() == NUM_THEATRES
    # every theatre x 7 days x 10-15 shows a day
    assert NUM_THEATRES * 7 * 10 <= Showtime.objects.count() <= NUM_THEATRES * 7 * 15
    assert not Showtime.objects.exclude(source="seed").exists()
    assert f"Seeded {NUM_CITIES} cities" in output


def test_real_cinemas_and_films():
    run_seed()

    assert Theatre.objects.filter(name="PVR Sathyam", area="Royapettah").exists()
    assert Theatre.objects.filter(name="INOX GVK One", city__slug="hyderabad").exists()
    assert Movie.objects.filter(title="Dune: Part Three", language="English").exists()


def test_every_theatre_is_on_the_map_in_its_own_city():
    """Each cinema has coordinates, and they are within ~35 km of its city's other cinemas.

    This catches a wrong lookup, e.g. a "Fun Republic Mall" pin in Coimbatore instead of Mumbai.
    """
    run_seed()

    for city in City.objects.all():
        points = list(city.theatres.values_list("name", "latitude", "longitude"))
        middle_lat = sum(p[1] for p in points) / len(points)
        middle_lng = sum(p[2] for p in points) / len(points)
        for name, lat, lng in points:
            # 1 degree is about 111 km; 0.32 degrees is about 35 km.
            assert abs(lat - middle_lat) < 0.32 and abs(lng - middle_lng) < 0.32, name


def test_every_film_has_a_tmdb_poster():
    run_seed()

    assert not Movie.objects.filter(poster_url="").exists()
    assert Movie.objects.filter(poster_url__startswith="https://image.tmdb.org/").count() == len(
        FILMS
    )
    assert Movie.objects.get(title="King 100").poster_url.endswith(
        "7EnXsmIxf4vpyPxJudbviZMq3wL.jpg"
    )


def test_ahmedabad_has_its_real_cinemas_on_the_map():
    run_seed()

    ahmedabad = Theatre.objects.filter(city__slug="ahmedabad")
    assert ahmedabad.count() == 6
    assert ahmedabad.filter(name="PVR Acropolis", area="Thaltej").exists()
    assert not ahmedabad.filter(latitude__isnull=True).exists()
    assert Showtime.objects.filter(theatre__city__slug="ahmedabad").exists()


def test_every_theatre_runs_10_to_15_shows_a_day():
    run_seed()

    per_theatre_day = (
        Showtime.objects.annotate(day=TruncDate("start_time"))
        .values("theatre", "day")
        .annotate(shows=Count("id"))
    )

    assert len(per_theatre_day) == NUM_THEATRES * 7
    assert all(10 <= row["shows"] <= 15 for row in per_theatre_day)


def test_no_show_before_a_film_is_released():
    run_seed()

    early = Showtime.objects.filter(start_time__date__lt=F("movie__release_date"))

    assert not early.exists()


def test_shows_on_one_screen_never_overlap():
    """Each show must end (plus turnaround) before the next one on the same screen starts."""
    run_seed()

    by_screen = defaultdict(list)
    for show in Showtime.objects.select_related("movie"):
        by_screen[(show.theatre_id, show.screen_name)].append(show)

    for shows in by_screen.values():
        shows.sort(key=lambda show: show.start_time)
        for before, after in pairwise(shows):  # (1st, 2nd), (2nd, 3rd), ...
            ends = before.start_time + timedelta(minutes=before.movie.runtime_minutes)
            assert ends <= after.start_time


def test_every_show_has_a_screen_name():
    run_seed()

    names = set(Showtime.objects.values_list("screen_name", flat=True))

    assert names <= {"Screen 1", "Screen 2", "Screen 3", "Screen 4"}
    assert {"Screen 1", "Screen 2", "Screen 3"} <= names


def test_premium_formats_only_for_big_films():
    run_seed()

    big_titles = {film.title for film in FILMS if film.big}
    premium = Showtime.objects.exclude(format=Showtime.Format.TWO_D)

    assert premium.exists()
    assert set(premium.values_list("movie__title", flat=True)) <= big_titles


def test_same_seed_gives_the_same_data():
    run_seed("--seed", "42")
    first = snapshot()

    run_seed("--reset", "--seed", "42")

    assert snapshot() == first


def test_different_seed_gives_different_data():
    run_seed("--seed", "42")
    first = snapshot()

    run_seed("--reset", "--seed", "7")

    assert snapshot()["showtimes"] != first["showtimes"]


def test_running_twice_without_reset_fails_clearly():
    run_seed()
    with pytest.raises(CommandError, match="--reset"):
        run_seed()
    # The failed run created nothing extra.
    assert City.objects.count() == NUM_CITIES


def test_reset_keeps_rows_from_other_sources():
    """--reset only deletes source="seed" rows. Data typed into the admin survives."""
    run_seed()
    manual_city = CityFactory(source="manual", name="Pune")

    run_seed("--reset")

    assert City.objects.filter(pk=manual_city.pk).exists()
    assert City.objects.filter(source="seed").count() == NUM_CITIES


# --- --reset keeps users' watchlists valid (D08.S1) ----------------------------------------------


def test_reset_keeps_catalogue_ids_so_watchlists_stay_valid():
    run_seed()
    city = City.objects.get(slug="chennai")
    movie = Movie.objects.get(title="Dune: Part Three")
    theatre = Theatre.objects.get(name="PVR Sathyam")
    watchlist = SubscriptionFactory(city=city, movie=movie, theatre=theatre)

    run_seed("--reset", "--seed", "7")

    watchlist.refresh_from_db()
    assert (watchlist.city_id, watchlist.movie_id, watchlist.theatre_id) == (
        city.id,
        movie.id,
        theatre.id,
    )
    assert Movie.objects.get(pk=movie.id).title == "Dune: Part Three"
    assert Showtime.objects.filter(theatre=theatre).exists()  # new showtimes were created


def test_reset_updates_changed_catalogue_rows_in_place():
    run_seed()
    movie = Movie.objects.get(external_id="movie-01")
    Movie.objects.filter(pk=movie.pk).update(title="Old title")

    run_seed("--reset")

    assert Movie.objects.get(pk=movie.pk).title == FILMS[0].title


def test_reset_removes_seed_rows_that_are_no_longer_listed():
    run_seed()
    MovieFactory(source="seed", external_id="movie-99", title="Dropped film")

    run_seed("--reset")

    assert not Movie.objects.filter(external_id="movie-99").exists()


def test_reset_refuses_to_delete_an_old_row_a_watchlist_still_uses():
    run_seed()
    dropped = MovieFactory(source="seed", external_id="movie-99", title="Dropped film")
    SubscriptionFactory(city=City.objects.first(), movie=dropped)

    with pytest.raises(CommandError, match="still used by"):
        run_seed("--reset")

    # atomic(): the failed refresh changed nothing, not even the showtimes.
    assert Movie.objects.filter(pk=dropped.pk).exists()
    assert Showtime.objects.exists()

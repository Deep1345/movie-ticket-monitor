"""factory_boy factories: build valid test objects in one line.

A factory knows a sensible default for every required field, so a test only spells out what it
actually cares about:

    ShowtimeFactory()                                   # a show tomorrow 19:45, with its own
                                                        # movie, theatre and city
    ShowtimeFactory(status=Showtime.Status.SOLD_OUT, seats_left=0)
    ShowtimeFactory(movie=movie, theatre__city=pune)    # "__" sets a field of a related object
    MovieFactory.create_batch(3, language="Tamil")      # three Tamil movies
    MovieFactory.build()                                # an unsaved object, no database

Calling a factory (or .create()) saves to the database; .build() doesn't.
"""

from datetime import datetime, time, timedelta
from decimal import Decimal

import factory
from django.utils import timezone
from django.utils.text import slugify

from catalog.models import City, Movie, Showtime, Theatre


def tomorrow_at(hour, minute=0):
    """An aware datetime tomorrow at the given Indian time.

    Relative to now on purpose: the API hides shows that have started, so a fixed date in a
    factory would silently become "the past" one day and break tests.
    """
    day = timezone.localdate() + timedelta(days=1)
    return datetime.combine(day, time(hour, minute), tzinfo=timezone.get_current_timezone())


class CityFactory(factory.django.DjangoModelFactory):
    """A city. CityFactory(name="Pune") gets the slug "pune" automatically."""

    class Meta:
        model = City

    source = "test"
    # Sequence: n counts up for every object, so these values never clash between objects.
    external_id = factory.Sequence(lambda n: f"city-{n}")
    name = factory.Sequence(lambda n: f"City {n}")
    # LazyAttribute: computed from the object's other fields (after overrides are applied).
    slug = factory.LazyAttribute(lambda city: slugify(city.name))


class MovieFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Movie

    source = "test"
    external_id = factory.Sequence(lambda n: f"movie-{n}")
    title = factory.Sequence(lambda n: f"Movie {n}")
    language = "Hindi"
    certificate = Movie.Certificate.UA
    runtime_minutes = 150
    # LazyFunction: called fresh for each object (not once when this file is imported).
    release_date = factory.LazyFunction(timezone.localdate)


class TheatreFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Theatre

    source = "test"
    external_id = factory.Sequence(lambda n: f"theatre-{n}")
    # SubFactory: creates the related city too, unless the test passes city=... itself.
    city = factory.SubFactory(CityFactory)
    name = factory.Sequence(lambda n: f"Theatre {n}")
    area = "Centre"


class ShowtimeFactory(factory.django.DjangoModelFactory):
    """An upcoming showtime: tomorrow at 19:45 Indian time, available, 100 seats left."""

    class Meta:
        model = Showtime

    source = "test"
    external_id = factory.Sequence(lambda n: f"show-{n}")
    movie = factory.SubFactory(MovieFactory)
    theatre = factory.SubFactory(TheatreFactory)
    start_time = factory.LazyFunction(lambda: tomorrow_at(19, 45))
    language = factory.LazyAttribute(lambda show: show.movie.language)  # not dubbed by default
    price = Decimal("250.00")
    seats_left = 100
    # format and status: the model defaults (2D, available).

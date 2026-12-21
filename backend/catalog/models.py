"""Catalogue models: City, Movie, Theatre and Showtime.

These four tables describe *what is showing where and when*. Later, the ingestion app (Day 18)
fills them from a ticketing provider, and the alerts app (Day 10) watches them for changes.

Every model inherits from ProviderRecord, which records *where a row came from* (its source) and
*what that source calls it* (its external_id). That lets us safely re-import the same data again
and again without creating duplicates.
"""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class ProviderRecord(models.Model):
    """Fields shared by every catalogue model.

    This is an *abstract* model: Django creates no table for it. Each child model (City, Movie, ...)
    gets its own copy of these fields and of the unique constraint below.
    """

    # Where the row came from: "seed" (our test data) or "synthetic" (the fake provider).
    source = models.CharField(max_length=50)
    # The ID that the source uses for this row. It is only unique *within* one source.
    external_id = models.CharField(max_length=100)
    # Set automatically to "now" every time the row is saved.
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
        constraints = [
            # The database itself refuses a second row with the same (source, external_id).
            # This makes re-importing safe: an import "updates or creates" instead of duplicating.
            # "%(app_label)s_%(class)s" is filled in per child model, e.g. "catalog_movie_...",
            # because every constraint name in the database must be unique.
            models.UniqueConstraint(
                fields=["source", "external_id"],
                name="%(app_label)s_%(class)s_unique_source_external_id",
            ),
        ]


class City(ProviderRecord):
    """A city with cinemas, for example Bengaluru."""

    name = models.CharField(max_length=100)
    # A URL-friendly version of the name, for example "bengaluru". Used in URLs and commands.
    slug = models.SlugField(max_length=100, unique=True)

    # Meta classes inherit from the parent's Meta so the unique constraint above is kept.
    class Meta(ProviderRecord.Meta):
        ordering = ["name"]
        verbose_name_plural = "cities"

    def __str__(self):
        return self.name


class Movie(ProviderRecord):
    """A film. The same movie can play in many theatres and cities."""

    class Certificate(models.TextChoices):
        """Indian film certificates (CBFC). The first value is stored, the second is displayed."""

        U = "U", "U (Universal)"
        UA = "UA", "UA (Parental guidance)"
        A = "A", "A (Adults only)"
        S = "S", "S (Specialised audience)"

    title = models.CharField(max_length=200)
    # The film's original language. A single showtime can be in a different (dubbed) language.
    language = models.CharField(max_length=50)
    certificate = models.CharField(max_length=2, choices=Certificate.choices)
    # Length of the film in minutes. "Positive" adds a database check that it is never negative.
    runtime_minutes = models.PositiveSmallIntegerField()
    release_date = models.DateField()
    # A link to the poster image (we don't store the image ourselves). Blank = no poster yet;
    # the UI then draws its own generated artwork instead.
    poster_url = models.URLField(max_length=500, blank=True)

    class Meta(ProviderRecord.Meta):
        ordering = ["title"]

    def __str__(self):
        return f"{self.title} ({self.language})"


class Theatre(ProviderRecord):
    """A cinema building in a city, for example "PVR Forum Mall" in Bengaluru."""

    # PROTECT: the database refuses to delete a city that still has theatres.
    # That stops one accidental click in the admin from wiping out a whole city's data.
    # related_name lets us write city.theatres.all() instead of city.theatre_set.all().
    city = models.ForeignKey(City, on_delete=models.PROTECT, related_name="theatres")
    name = models.CharField(max_length=200)
    # The neighbourhood, for example "Koramangala".
    area = models.CharField(max_length=100)
    # Where the cinema is, for the map. Optional: a theatre without coordinates is simply left
    # off the map. FloatField (not Decimal like prices) because nobody adds up coordinates, and
    # 5 decimal places of a float is already about 1 metre.
    latitude = models.FloatField(
        null=True, blank=True, validators=[MinValueValidator(-90), MaxValueValidator(90)]
    )
    longitude = models.FloatField(
        null=True, blank=True, validators=[MinValueValidator(-180), MaxValueValidator(180)]
    )

    class Meta(ProviderRecord.Meta):
        ordering = ["name"]
        constraints = [
            *ProviderRecord.Meta.constraints,
            # Half a location is useless: the database requires both coordinates or neither.
            models.CheckConstraint(
                condition=models.Q(latitude__isnull=True, longitude__isnull=True)
                | models.Q(latitude__isnull=False, longitude__isnull=False),
                name="theatre_lat_lng_both_or_neither",
            ),
        ]

    def __str__(self):
        return f"{self.name}, {self.city}"


class Showtime(ProviderRecord):
    """One screening of a movie in a theatre at a specific time. Users get alerts about these."""

    class Format(models.TextChoices):
        """How the film is projected."""

        TWO_D = "2D", "2D"
        THREE_D = "3D", "3D"
        IMAX_2D = "IMAX_2D", "IMAX 2D"
        IMAX_3D = "IMAX_3D", "IMAX 3D"
        FOUR_DX = "4DX", "4DX"

    class Status(models.TextChoices):
        """How easy it is to get a ticket. A change of status can trigger an alert."""

        AVAILABLE = "available", "Available"
        FILLING_FAST = "filling_fast", "Filling fast"
        SOLD_OUT = "sold_out", "Sold out"
        CANCELLED = "cancelled", "Cancelled"

    # CASCADE: if a movie or theatre is deleted, its showtimes are deleted too.
    # A showtime makes no sense without its movie or its theatre.
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name="showtimes")
    theatre = models.ForeignKey(Theatre, on_delete=models.CASCADE, related_name="showtimes")
    # Stored in UTC by PostgreSQL (because USE_TZ = True), shown in Indian time.
    start_time = models.DateTimeField()
    format = models.CharField(max_length=10, choices=Format.choices, default=Format.TWO_D)
    # The language of this screening (may differ from the movie's original language if dubbed).
    language = models.CharField(max_length=50)
    # DecimalField, not FloatField: money must be exact.
    # With floats, 0.1 + 0.2 gives 0.30000000000000004.
    price = models.DecimalField(max_digits=8, decimal_places=2)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.AVAILABLE)
    seats_left = models.PositiveIntegerField()
    # Which hall inside the theatre, e.g. "Screen 2" or "Audi 4". Optional: not every
    # provider tells us, so blank means "unknown" (CharFields use "" rather than NULL for that).
    screen_name = models.CharField(max_length=50, blank=True)

    class Meta(ProviderRecord.Meta):
        ordering = ["start_time"]
        indexes = [
            # Speeds up "showtimes in this theatre, in time order" (the theatre page).
            models.Index(fields=["theatre", "start_time"], name="showtime_theatre_start_idx"),
            # Speeds up "showtimes of this movie, in time order" (the movie page).
            models.Index(fields=["movie", "start_time"], name="showtime_movie_start_idx"),
        ]

    def __str__(self):
        # localtime() converts the stored UTC time to TIME_ZONE (Asia/Kolkata) for display.
        local_start = timezone.localtime(self.start_time)
        return f"{self.movie.title} at {self.theatre.name} on {local_start:%Y-%m-%d %H:%M}"

"""Watchlist models.

A Subscription is one saved rule: "tell me when something happens to shows matching this". For
example: "Avengers: Doomsday, in Chennai, IMAX only, between 24 and 26 December, when seats become
available again". The API calls these "watchlists"; in code they are Subscriptions, because a user
*subscribes* to change events.

Matching rule (implemented on Day 11): every field left empty means "any". A subscription with only
a city alerts about every movie, every theatre and every format in that city.
"""

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models

from catalog.models import City, Movie, Showtime, Theatre


class EventType(models.TextChoices):
    """The kinds of change a user can be alerted about.

    Defined here once and reused by the alerts app on Day 10 (ChangeEvent.type), so the two lists
    can never drift apart.
    """

    NEW_MOVIE_IN_CITY = "new_movie_in_city", "New movie in the city"
    NEW_SHOWTIME = "new_showtime", "New showtime"
    SEATS_AVAILABLE = "seats_available", "Seats available again"
    FILLING_FAST = "filling_fast", "Filling fast"
    SOLD_OUT = "sold_out", "Sold out"
    CANCELLED = "cancelled", "Cancelled"


class Subscription(models.Model):
    """One user's watchlist: which shows to watch, and which changes to be alerted about."""

    # CASCADE: deleting a user account deletes their watchlists (they are personal data).
    # related_name: user.subscriptions.all() instead of user.subscription_set.all().
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="subscriptions"
    )
    # PROTECT on the catalogue links: deleting a city, movie or theatre must never silently delete
    # people's watchlists. The database refuses the delete instead, and someone has to decide.
    # The city is required: alerts are always "in a city" (a provider is synced per city).
    city = models.ForeignKey(City, on_delete=models.PROTECT, related_name="subscriptions")
    # null=True, blank=True: optional. NULL in the database means "any movie" / "any theatre".
    movie = models.ForeignKey(
        Movie, on_delete=models.PROTECT, related_name="subscriptions", null=True, blank=True
    )
    theatre = models.ForeignKey(
        Theatre, on_delete=models.PROTECT, related_name="subscriptions", null=True, blank=True
    )
    # Empty string = any format. (Text fields use "" for "nothing", not NULL, so there is only one
    # way to say "empty".)
    format = models.CharField(max_length=10, choices=Showtime.Format.choices, blank=True)
    # Only shows on or after date_from, and on or before date_to (Indian dates). NULL = no limit.
    date_from = models.DateField(null=True, blank=True)
    date_to = models.DateField(null=True, blank=True)
    # A PostgreSQL array column: one row holds a list like ["sold_out", "seats_available"].
    # Simpler than a separate table for a short, fixed list of choices, and PostgreSQL can still
    # query inside it (event_types__contains=["sold_out"]). Empty list = all event types.
    # default=list (the function, not []): each new row gets its own fresh empty list.
    event_types = ArrayField(
        models.CharField(max_length=30, choices=EventType.choices), default=list, blank=True
    )
    # Paused watchlists stay saved but produce no alerts.
    is_active = models.BooleanField(default=True)
    # auto_now_add: set once, when the row is created. Day 11 uses it so a watchlist only gets
    # alerts about changes that happen *after* it was created.
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # Newest first: the order a "My watchlists" page wants.
        ordering = ["-created_at", "-id"]
        constraints = [
            # A backstop in the database for the serializer's check (D08.S2): even code that
            # skips the API can't save a date range that ends before it starts.
            models.CheckConstraint(
                condition=models.Q(date_from__isnull=True)
                | models.Q(date_to__isnull=True)
                | models.Q(date_to__gte=models.F("date_from")),
                name="subscription_date_to_after_date_from",
            ),
        ]

    def __str__(self):
        target = self.movie.title if self.movie_id else "any movie"
        return f"{self.user} · {target} in {self.city}"

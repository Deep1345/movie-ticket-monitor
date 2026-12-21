"""Filters for the catalogue API, using django-filter.

A FilterSet maps URL query parameters to queryset filters. For example, with TheatreFilter,
the URL /api/theatres/?city=bengaluru becomes Theatre.objects.filter(city__slug="bengaluru").
drf-spectacular also reads FilterSets, so every filter appears in Swagger UI automatically.
"""

import django_filters
from django.utils import timezone

from .models import Movie, Showtime, Theatre

# Every status except "cancelled". A cancelled show doesn't mean the movie is playing, but a
# sold-out show does (and users may want an alert if seats come back).
SHOWING_STATUSES = [status for status in Showtime.Status if status != Showtime.Status.CANCELLED]


class MovieFilter(django_filters.FilterSet):
    """Filters for /api/movies/: ?city=<slug> and ?language=<language>."""

    city = django_filters.CharFilter(
        method="filter_showing_in_city",
        help_text=(
            "City slug, e.g. 'bengaluru'. Only movies with an upcoming, "
            "non-cancelled showtime there."
        ),
    )
    # iexact = case-insensitive exact match, so ?language=hindi also finds "Hindi".
    language = django_filters.CharFilter(
        lookup_expr="iexact",
        help_text="Original language of the movie, e.g. 'Hindi' (case-insensitive).",
    )

    class Meta:
        model = Movie
        fields = ["city", "language"]

    def filter_showing_in_city(self, queryset, name, value):
        """Keep movies with at least one showtime in this city that is upcoming and not cancelled.

        All conditions are in ONE .filter() call, so they apply to the SAME showtime:
        "a showtime in this city AND in the future AND not cancelled". (Separate .filter() calls
        could each be satisfied by a different showtime.)

        Why status__in instead of ~Q(showtimes__status="cancelled")? On a relation with many rows,
        Django turns a negated condition into a subquery meaning "the movie has NO cancelled
        showtime at all", so one cancelled show anywhere would hide the movie. Listing the
        allowed statuses keeps the condition about the same showtime.

        Following showtimes -> theatre -> city is a JOIN, so a movie with 50 matching
        showtimes would appear 50 times. distinct() removes those duplicates.
        """
        return queryset.filter(
            showtimes__theatre__city__slug=value,
            showtimes__start_time__gte=timezone.now(),
            showtimes__status__in=SHOWING_STATUSES,
        ).distinct()


class TheatreFilter(django_filters.FilterSet):
    """Filters for /api/theatres/: ?city=<slug>."""

    # field_name follows the foreign key: Theatre.city -> City.slug
    city = django_filters.CharFilter(
        field_name="city__slug", help_text="City slug, e.g. 'bengaluru'."
    )

    class Meta:
        model = Theatre
        fields = ["city"]


class ShowtimeFilter(django_filters.FilterSet):
    """Filters for /api/showtimes/: ?city=, ?movie=, ?theatre=, ?date=, ?format= and ?language=."""

    city = django_filters.CharFilter(
        field_name="theatre__city__slug", help_text="City slug, e.g. 'bengaluru'."
    )
    # NumberFilter compares the id directly: WHERE movie_id = 5. An unknown id simply gives an
    # empty list. (The alternative, ModelChoiceFilter, first looks the movie up to validate it:
    # one more query, and a 400 error for unknown ids.)
    movie = django_filters.NumberFilter(field_name="movie", help_text="Movie id.")
    theatre = django_filters.NumberFilter(field_name="theatre", help_text="Theatre id.")
    # __date takes the date part of start_time *in the current time zone* (Asia/Kolkata), so
    # ?date=2026-12-20 means 20 December in India, even though PostgreSQL stores UTC.
    date = django_filters.DateFilter(
        field_name="start_time",
        lookup_expr="date",
        help_text="Show date in Indian time, YYYY-MM-DD.",
    )
    # ChoiceFilter only accepts the model's formats. Anything else gives a 400 error listing
    # the valid choices, instead of silently returning nothing.
    format = django_filters.ChoiceFilter(
        choices=Showtime.Format.choices, help_text="Screen format."
    )
    # The language of the *screening*, not the movie's original language: ?language=tamil also
    # finds Avengers shown dubbed in Tamil. A CharFilter (not a ChoiceFilter like format),
    # because languages are free text with no fixed list. iexact = case-insensitive exact match.
    language = django_filters.CharFilter(
        lookup_expr="iexact",
        help_text=(
            "Language of the screening, e.g. 'Tamil' (case-insensitive; includes dubbed shows)."
        ),
    )

    class Meta:
        model = Showtime
        fields = ["city", "movie", "theatre", "date", "format", "language"]

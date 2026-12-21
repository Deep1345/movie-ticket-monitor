"""API views for the public catalogue: cities, movies, theatres and showtimes.

A *viewset* groups the actions for one resource (list, retrieve, ...). The router in
catalog/urls.py turns each viewset into URLs. All of these are read-only (GET only).

The catalogue is public: every viewset sets permission_classes = [AllowAny] explicitly, because
the project default (settings.REST_FRAMEWORK) is IsAuthenticated, meaning "logged-in users only".

The four list endpoints are cached (CachedListMixin, catalog/cache.py): an identical request within
CATALOG_CACHE_SECONDS is answered from Redis without touching the database, and any change to the
catalogue invalidates all of them at once. Detail endpoints (/api/movies/{id}/) are not cached.
"""

from django.db.models import Count, Q
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, mixins, viewsets
from rest_framework.permissions import AllowAny

from .cache import CachedListMixin
from .filters import SHOWING_STATUSES, MovieFilter, ShowtimeFilter, TheatreFilter
from .models import City, Movie, Showtime, Theatre
from .serializers import (
    CityWithCountsSerializer,
    MovieSerializer,
    ShowtimeSerializer,
    TheatreSerializer,
)


class CityViewSet(CachedListMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """GET /api/cities/ — all cities, each with its number of movies showing and theatres.

    Built from a mixin instead of ReadOnlyModelViewSet because the API contract only has a list
    endpoint for cities (no /api/cities/{id}/). ListModelMixin adds just the `list` action.
    """

    permission_classes = [AllowAny]  # public: no login needed

    queryset = City.objects.all()
    serializer_class = CityWithCountsSerializer

    def get_queryset(self):
        """Cities with two counts, computed by PostgreSQL in the same query (GROUP BY city).

        annotate() adds a calculated value to *each row*: here, each city gets movie_count and
        theatre_count. (aggregate() would instead return ONE value for the whole table, e.g.
        "total theatres in all cities", as a dict rather than rows.)

        Why distinct=True on both counts: two annotations that follow relations make Django JOIN
        city -> theatres -> showtimes. Each city row is repeated once per theatre-showtime pair,
        so a plain Count("theatres") would count every theatre once per showtime it has.
        distinct=True counts each theatre (and each movie) only once per city.

        Lives in get_queryset() (not the class attribute) because "upcoming" uses timezone.now(),
        which must be the time of this request, not the time the server started.
        """
        # Q(...) objects are conditions you can combine with & (and), | (or), ~ (not). Here they
        # restrict which joined showtimes count towards movie_count, the same rule as the
        # /api/movies/?city= filter: upcoming and not cancelled.
        showing = Q(theatres__showtimes__start_time__gte=timezone.now()) & Q(
            theatres__showtimes__status__in=SHOWING_STATUSES
        )
        return (
            super()
            .get_queryset()
            .annotate(
                movie_count=Count("theatres__showtimes__movie", distinct=True, filter=showing),
                theatre_count=Count("theatres", distinct=True),
            )
            # Explicit order: Django does NOT apply Meta.ordering to a query that GROUPs BY
            # (as annotate with Count does). Without this, PostgreSQL returns any order, and
            # pagination could show a city twice or skip one between pages.
            .order_by("name")
        )


class MovieViewSet(CachedListMixin, viewsets.ReadOnlyModelViewSet):
    """GET /api/movies/ (list) and GET /api/movies/{id}/ (detail).

    Filters: ?city=<slug>, ?language=<language>, ?search=<words in the title>.
    """

    permission_classes = [AllowAny]  # public: no login needed

    queryset = Movie.objects.all()
    serializer_class = MovieSerializer
    # Setting filter_backends here replaces the global default, so DjangoFilterBackend is
    # listed again next to SearchFilter (which adds the ?search= parameter).
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_class = MovieFilter
    # ?search=monsoon finds titles containing "monsoon", case-insensitive (SQL: ILIKE '%monsoon%').
    search_fields = ["title"]


class TheatreViewSet(CachedListMixin, viewsets.ReadOnlyModelViewSet):
    """GET /api/theatres/ (list) and GET /api/theatres/{id}/ (detail). Filter: ?city=<slug>."""

    permission_classes = [AllowAny]  # public: no login needed

    # select_related("city") JOINs the city table into the same query. The serializer nests the
    # city, so without this every theatre on the page would trigger its own query for its city.
    queryset = Theatre.objects.select_related("city")
    serializer_class = TheatreSerializer
    filterset_class = TheatreFilter


class ShowtimeViewSet(CachedListMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """GET /api/showtimes/ — upcoming showtimes with status and seats left, earliest first.

    Shows that have already started are never listed: users can't book them, so they are noise.
    Filters: ?city=<slug>, ?movie=<id>, ?theatre=<id>, ?date=YYYY-MM-DD, ?format=<format>.
    List only, as in the API contract.
    """

    permission_classes = [AllowAny]  # public: no login needed

    # One query loads each showtime together with its movie, theatre and the theatre's city
    # (three JOINs), because the serializer shows all four. Without select_related, a page of
    # 20 showtimes would need up to 60 extra queries.
    #
    # Ordering by start_time alone is not enough for pagination: many shows start at the same
    # time, and PostgreSQL may return ties in a different order on each query, so a row could
    # appear on two pages or on none. Adding "id" makes the order unique and stable.
    queryset = Showtime.objects.select_related("movie", "theatre__city").order_by(
        "start_time", "id"
    )
    serializer_class = ShowtimeSerializer
    filterset_class = ShowtimeFilter

    def get_queryset(self):
        """Only showtimes that haven't started yet. DRF calls this once per request.

        Why here and not in `queryset = ...` above? The class body runs once, when the server
        starts. timezone.now() written there would freeze at that moment, and shows would never
        drop off the list. Inside get_queryset(), "now" is fresh for every request.

        The URL filters (?city=, ?date=, ...) are applied afterwards, on top of this queryset.
        """
        return super().get_queryset().filter(start_time__gte=timezone.now())

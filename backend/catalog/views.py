"""API views for the public catalogue: cities, movies, theatres and showtimes.

A *viewset* groups the actions for one resource (list, retrieve, ...). The router in
catalog/urls.py turns each viewset into URLs. All of these are read-only (GET only).

The catalogue is public: every viewset sets permission_classes = [AllowAny] explicitly, because
the project default (settings.REST_FRAMEWORK) is IsAuthenticated, meaning "logged-in users only".
"""

from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, mixins, viewsets
from rest_framework.permissions import AllowAny

from .filters import MovieFilter, ShowtimeFilter, TheatreFilter
from .models import City, Movie, Showtime, Theatre
from .serializers import CitySerializer, MovieSerializer, ShowtimeSerializer, TheatreSerializer


class CityViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """GET /api/cities/ — all cities.

    Built from a mixin instead of ReadOnlyModelViewSet because the API contract only has a list
    endpoint for cities (no /api/cities/{id}/). ListModelMixin adds just the `list` action.
    """

    permission_classes = [AllowAny]  # public: no login needed

    queryset = City.objects.all()
    serializer_class = CitySerializer


class MovieViewSet(viewsets.ReadOnlyModelViewSet):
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


class TheatreViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/theatres/ (list) and GET /api/theatres/{id}/ (detail). Filter: ?city=<slug>."""

    permission_classes = [AllowAny]  # public: no login needed

    # select_related("city") JOINs the city table into the same query. The serializer nests the
    # city, so without this every theatre on the page would trigger its own query for its city.
    queryset = Theatre.objects.select_related("city")
    serializer_class = TheatreSerializer
    filterset_class = TheatreFilter


class ShowtimeViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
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

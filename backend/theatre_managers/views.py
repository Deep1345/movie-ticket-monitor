"""The theatre manager API, all under /api/manage/ (Day 14b).

    GET    /api/manage/theatres/                 the theatres you manage
    GET    /api/manage/movies/                   movies you can schedule
    GET    /api/manage/showtimes/?theatre=&date= upcoming shows of one of your theatres
    POST   /api/manage/showtimes/                add a show            -> "New showtime" alert
    GET    /api/manage/showtimes/{id}/           one show
    PATCH  /api/manage/showtimes/{id}/           change price, seats, screen (no alert)
    POST   /api/manage/showtimes/{id}/status/    filling fast / sold out / reopen / cancel
    DELETE /api/manage/showtimes/{id}/           delete a show nobody was alerted about

Only theatre managers get in (403 for other users, 401 when logged out). A manager only ever
sees their own theatres' shows: any other show is a 404, as if it didn't exist.
"""

from datetime import datetime, time, timedelta

from django.db.models import Count, Q
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from catalog.models import Movie, Showtime, Theatre

from . import services
from .serializers import (
    AddShowSerializer,
    EditShowSerializer,
    ManagedShowtimeSerializer,
    ManagedTheatreSerializer,
    ManagerMovieSerializer,
    ShowChangeResultSerializer,
    StatusChangeSerializer,
)


class IsTheatreManager(BasePermission):
    message = "This page is for theatre managers."

    def has_permission(self, request, view):
        return services.is_manager(request.user)


class ManagerAPIMixin:
    permission_classes = [IsTheatreManager]
    pagination_class = None  # one theatre's shows: a short list, no pages needed
    throttle_scope = "manage"

    def get_throttles(self):
        # Changes get an extra, stricter limit ("manage"): each one can alert many people.
        throttles = super().get_throttles()
        if self.request.method not in ("GET", "HEAD", "OPTIONS"):
            throttles.append(ScopedRateThrottle())
        return throttles


class ManagedTheatreList(ManagerAPIMixin, ListAPIView):
    serializer_class = ManagedTheatreSerializer

    @extend_schema(summary="The theatres you manage")
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Theatre.objects.none()  # the API docs generator, not a real request
        theatres = (
            services.managed_theatres(self.request.user)
            .select_related("city")
            .annotate(
                upcoming_shows=Count(
                    "showtimes", filter=Q(showtimes__start_time__gt=timezone.now())
                )
            )
            .order_by("city__name", "name")
        )
        theatres = list(theatres)
        # The screens each theatre uses, for the "Screen" suggestions in the Add show form.
        screens = {}
        for theatre_id, name in (
            Showtime.objects.filter(theatre__in=theatres)
            .exclude(screen_name="")
            # order_by() with nothing: drop Showtime's default ordering (start_time). Otherwise
            # DISTINCT also looks at start_time, and every show's screen comes back again.
            .order_by()
            .values_list("theatre_id", "screen_name")
            .distinct()
        ):
            screens.setdefault(theatre_id, []).append(name)
        for theatre in theatres:
            theatre.screens = sorted(screens.get(theatre.id, []))
        return theatres


class ManagerMovieList(ManagerAPIMixin, ListAPIView):
    serializer_class = ManagerMovieSerializer
    queryset = Movie.objects.order_by("title")

    @extend_schema(summary="Movies you can schedule")
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


def change_response(result, request, code=status.HTTP_200_OK):
    show = ManagedShowtimeViewSet.annotated(
        services.managed_showtimes(request.user).filter(pk=result.showtime.pk)
    ).get()
    body = {
        "showtime": ManagedShowtimeSerializer(show).data,
        "alerts": {
            "events": [str(event.type) for event in result.events],
            "notifications": result.notifications,
        },
    }
    return Response(body, status=code)


class ManagedShowtimeViewSet(
    ManagerAPIMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = ManagedShowtimeSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    @staticmethod
    def annotated(queryset):
        return queryset.select_related("movie").annotate(
            alerts_sent=Count("change_events__notifications", distinct=True)
        )

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Showtime.objects.none()  # the API docs generator, not a real request
        shows = self.annotated(services.managed_showtimes(self.request.user)).order_by(
            "start_time", "id"
        )
        if self.action != "list":
            return shows  # a single show: found by id among the manager's own shows

        theatre = self.request.query_params.get("theatre")
        if not theatre or not theatre.isdigit():
            raise ValidationError({"theatre": ["Choose one of your theatres."]})
        shows = shows.filter(theatre_id=theatre, start_time__gt=timezone.now())
        day = self.request.query_params.get("date")
        if day:
            try:
                start = datetime.combine(
                    datetime.strptime(day, "%Y-%m-%d").date(),
                    time.min,
                    tzinfo=timezone.get_current_timezone(),
                )
            except ValueError:
                raise ValidationError({"date": ["Use the format YYYY-MM-DD."]}) from None
            shows = shows.filter(start_time__gte=start, start_time__lt=start + timedelta(days=1))
        return shows

    @extend_schema(
        summary="Upcoming shows of one of your theatres",
        parameters=[
            OpenApiParameter("theatre", OpenApiTypes.INT, required=True),
            OpenApiParameter("date", OpenApiTypes.DATE, description="One day (Indian time)."),
        ],
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(summary="One of your shows")
    def retrieve(self, request, *args, **kwargs):
        return super().retrieve(request, *args, **kwargs)

    @extend_schema(
        summary="Add a show (alerts matching watchlists)",
        request=AddShowSerializer,
        responses={201: ShowChangeResultSerializer},
    )
    def create(self, request):
        form = AddShowSerializer(data=request.data, context={"request": request})
        form.is_valid(raise_exception=True)
        result = services.add_show(user=request.user, **form.validated_data)
        return change_response(result, request, status.HTTP_201_CREATED)

    @extend_schema(
        summary="Change price, seats or screen (no alerts)",
        request=EditShowSerializer,
        responses={200: ShowChangeResultSerializer},
    )
    def partial_update(self, request, pk=None):
        show = self.get_object()
        form = EditShowSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        result = services.edit_show(user=request.user, showtime=show, **form.validated_data)
        return change_response(result, request)

    @extend_schema(
        summary="Mark filling fast, sold out, available again, or cancelled",
        request=StatusChangeSerializer,
        responses={200: ShowChangeResultSerializer},
    )
    @action(detail=True, methods=["post"])
    def status(self, request, pk=None):
        show = self.get_object()
        form = StatusChangeSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        result = services.change_status(
            user=request.user,
            showtime=show,
            new_status=form.validated_data["status"],
            seats_left=form.validated_data.get("seats_left"),
        )
        return change_response(result, request)

    @extend_schema(summary="Delete a show nobody was alerted about (otherwise cancel it)")
    def destroy(self, request, *args, **kwargs):
        services.delete_show(user=request.user, showtime=self.get_object())
        return Response(status=status.HTTP_204_NO_CONTENT)

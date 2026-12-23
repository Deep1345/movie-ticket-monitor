"""The watchlists API: /api/watchlists/ and /api/watchlists/{id}/.

    GET    /api/watchlists/        your watchlists, newest first (paginated, 20 per page)
    POST   /api/watchlists/        create one
    GET    /api/watchlists/{id}/   one of yours
    PATCH  /api/watchlists/{id}/   change some fields, e.g. {"is_active": false} to pause it
    DELETE /api/watchlists/{id}/   delete it

Every request needs a logged-in user. POST, PATCH and DELETE also need the CSRF token (the session
cookie logs you in, so Django checks the request really comes from our pages).
"""

from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import viewsets
from rest_framework.permissions import BasePermission, IsAuthenticated

from .models import Subscription
from .serializers import SubscriptionSerializer


class IsNotTheatreManager(BasePermission):
    """Theatre manager accounts are only for managing shows (Day 14b): they don't follow
    shows themselves, so they have no watchlists (and so never get alerts)."""

    message = "Theatre manager accounts can't have watchlists."

    def has_permission(self, request, view):
        return not request.user.theatre_roles.exists()


@extend_schema_view(
    list=extend_schema(summary="Your watchlists, newest first"),
    create=extend_schema(summary="Create a watchlist"),
    retrieve=extend_schema(summary="One of your watchlists"),
    partial_update=extend_schema(summary="Change a watchlist (e.g. pause it)"),
    destroy=extend_schema(summary="Delete a watchlist"),
)
class SubscriptionViewSet(viewsets.ModelViewSet):
    """A user's own watchlists. Other users' watchlists don't exist as far as this API is concerned.

    The protection is in get_queryset(): every action (list, retrieve, update, delete) starts
    from "watchlists of the logged-in user". Looking up someone else's id therefore finds nothing
    and returns 404, the same as an id that was never used. (A 403 would confirm the id exists.)
    """

    serializer_class = SubscriptionSerializer
    # The project default already requires login; written here too so it's obvious when reading.
    permission_classes = [IsAuthenticated, IsNotTheatreManager]
    # ModelViewSet also offers PUT (replace the whole object). The API contract only has PATCH,
    # which is all a client needs, so PUT is switched off and returns 405 Method Not Allowed.
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        """Only the logged-in user's watchlists, with city, movie and theatre in the same query."""
        # drf-spectacular builds the API docs by calling this without a real logged-in user.
        if getattr(self, "swagger_fake_view", False):
            return Subscription.objects.none()
        return Subscription.objects.filter(user=self.request.user).select_related(
            "city", "movie", "theatre"
        )

    def perform_create(self, serializer):
        """Save a new watchlist for the logged-in user. The client can't choose the owner."""
        serializer.save(user=self.request.user)

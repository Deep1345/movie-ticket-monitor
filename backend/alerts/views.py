"""The notifications API (logged-in users only; each user sees only their own).

    GET  /api/notifications/                 your alerts, newest first (?unread=, ?after_id=)
    GET  /api/notifications/unread-count/    {"unread": 3}, for the badge
    POST /api/notifications/{id}/read/       mark one as read (returns it)
    POST /api/notifications/read-all/        mark all as read ({"marked": 3})

Notifications are created by the alert logic (Day 11), so there is no POST, PATCH or DELETE.
"""

from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .filters import NotificationFilter
from .models import Notification
from .serializers import NotificationSerializer, ReadAllSerializer, UnreadCountSerializer


@extend_schema_view(list=extend_schema(summary="Your notifications, newest first"))
class NotificationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Notifications of the logged-in user.

    As with watchlists, get_queryset() only ever contains the user's own rows, so someone else's
    notification id gives 404 on every endpoint (list, read).
    """

    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]
    filterset_class = NotificationFilter

    def get_queryset(self):
        """The user's notifications, with the event and everything it links to in one query."""
        if getattr(self, "swagger_fake_view", False):  # API docs generation: no real user
            return Notification.objects.none()
        return Notification.objects.filter(user=self.request.user).select_related(
            "event__city",
            "event__movie",
            "event__theatre__city",  # TheatreSummarySerializer shows the theatre's city slug
            "event__showtime",
        )

    # @action adds an extra endpoint to the viewset. detail=False: on the collection
    # (/notifications/unread-count/); detail=True: on one item (/notifications/{id}/read/).
    @extend_schema(
        summary="How many unread notifications you have", responses=UnreadCountSerializer
    )
    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        # COUNT(*) ... WHERE user_id = X AND NOT is_read: uses the small partial index.
        count = Notification.objects.filter(user=request.user, is_read=False).count()
        return Response({"unread": count})

    @extend_schema(summary="Mark one notification as read", request=None)
    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        """Idempotent: marking an already-read notification again changes nothing, still 200."""
        notification = self.get_object()  # 404 if it isn't yours
        if not notification.is_read:
            notification.is_read = True
            notification.save(update_fields=["is_read"])  # UPDATE only that column
        return Response(self.get_serializer(notification).data)

    @extend_schema(
        summary="Mark all your notifications as read", request=None, responses=ReadAllSerializer
    )
    @action(detail=False, methods=["post"], url_path="read-all")
    def read_all(self, request):
        # One UPDATE for all of them, instead of loading and saving each row.
        marked = Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        return Response({"marked": marked})

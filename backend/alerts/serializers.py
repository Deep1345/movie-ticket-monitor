"""Serializers for the notifications API: how an alert looks as JSON.

    {
      "id": 41, "is_read": false, "created_at": "2026-12-21T12:30:05+05:30", "subscription": 7,
      "message": "King · PVR Sathyam, Chennai · Thu 24 Dec, 7:05 pm",
      "event": {
        "id": 18, "type": "seats_available", "type_label": "Seats available again",
        "old_status": "sold_out", "new_status": "available", "created_at": "...",
        "city": {"id": 19, "name": "Chennai", "slug": "chennai"},
        "movie": {"id": 37, "title": "King", ...},           (null for some event types)
        "theatre": {"id": 109, "name": "PVR Sathyam", ...},  (null for new_movie_in_city)
        "showtime": {"id": 5012, "start_time": "...", ...}   (null if the show was removed)
      }
    }

Everything is read-only: notifications are created by the alert logic, never by clients.
"""

from rest_framework import serializers

from catalog.models import Showtime
from catalog.serializers import CitySerializer, MovieSummarySerializer, TheatreSummarySerializer

from .models import ChangeEvent, Notification


class ShowtimeBriefSerializer(serializers.ModelSerializer):
    """Just enough about the show to display it in an alert."""

    class Meta:
        model = Showtime
        fields = ["id", "start_time", "format", "language", "status", "seats_left"]


class ChangeEventSerializer(serializers.ModelSerializer):
    """What happened. Related objects are nested so the UI needs no extra requests."""

    # get_type_display() is Django's automatic "human label of a choice" method.
    type_label = serializers.CharField(source="get_type_display", read_only=True)
    city = CitySerializer(read_only=True)
    movie = MovieSummarySerializer(read_only=True, allow_null=True)
    theatre = TheatreSummarySerializer(read_only=True, allow_null=True)
    showtime = ShowtimeBriefSerializer(read_only=True, allow_null=True)

    class Meta:
        model = ChangeEvent
        fields = [
            "id",
            "type",
            "type_label",
            "old_status",
            "new_status",
            "created_at",
            "city",
            "movie",
            "theatre",
            "showtime",
        ]


class NotificationSerializer(serializers.ModelSerializer):
    """One alert for the logged-in user."""

    message = serializers.CharField(source="event.describe", read_only=True)
    event = ChangeEventSerializer(read_only=True)

    class Meta:
        model = Notification
        fields = ["id", "is_read", "created_at", "subscription", "message", "event"]
        read_only_fields = fields


# Small response shapes for the extra endpoints, so the API docs describe them exactly.
class UnreadCountSerializer(serializers.Serializer):
    unread = serializers.IntegerField(help_text="How many of your notifications are unread.")


class ReadAllSerializer(serializers.Serializer):
    marked = serializers.IntegerField(help_text="How many notifications were just marked read.")

"""JSON shapes for the manager API (/api/manage/...)."""

from rest_framework import serializers

from catalog.models import Movie, Showtime, Theatre

from .services import managed_theatres

Status = Showtime.Status


class ManagedTheatreSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    area = serializers.CharField()
    city = serializers.CharField(source="city.name")
    city_slug = serializers.CharField(source="city.slug")
    upcoming_shows = serializers.IntegerField(help_text="Shows that haven't started yet.")
    screens = serializers.ListField(
        child=serializers.CharField(), help_text="Screen names used by this theatre's shows."
    )


class ManagerMovieSerializer(serializers.ModelSerializer):
    """The movies a manager can schedule (every movie in the catalogue)."""

    class Meta:
        model = Movie
        fields = ["id", "title", "language", "certificate", "runtime_minutes"]


class ManagedShowtimeSerializer(serializers.ModelSerializer):
    """A show, as the manager sees it. The view annotates alerts_sent."""

    movie = ManagerMovieSerializer(read_only=True)
    alerts_sent = serializers.IntegerField(
        read_only=True, help_text="How many alerts users have received about this show."
    )
    can_delete = serializers.SerializerMethodField(
        help_text="True while nobody has been alerted about it (otherwise: cancel it)."
    )

    class Meta:
        model = Showtime
        fields = [
            "id",
            "movie",
            "theatre",
            "start_time",
            "format",
            "language",
            "price",
            "seats_left",
            "screen_name",
            "status",
            "source",
            "alerts_sent",
            "can_delete",
        ]

    def get_can_delete(self, show) -> bool:
        return getattr(show, "alerts_sent", 0) == 0


class AddShowSerializer(serializers.Serializer):
    """POST /api/manage/showtimes/: what a manager fills in to schedule a show."""

    # The real queryset (only your theatres) is set in __init__, once we know who's asking.
    theatre = serializers.PrimaryKeyRelatedField(queryset=Theatre.objects.none())
    movie = serializers.PrimaryKeyRelatedField(queryset=Movie.objects.all())
    start_time = serializers.DateTimeField()
    format = serializers.ChoiceField(choices=Showtime.Format.choices)
    language = serializers.CharField(max_length=50, required=False, allow_blank=True)
    price = serializers.DecimalField(max_digits=8, decimal_places=2, min_value=1, max_value=5000)
    seats_left = serializers.IntegerField(min_value=1, max_value=1000)
    screen_name = serializers.CharField(max_length=50, required=False, allow_blank=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Only the user's own theatres are valid choices. Any other id gets the same
        # "doesn't exist" error, so this can't be used to probe other theatres.
        request = self.context.get("request")  # None while the API docs are generated
        if request:
            self.fields["theatre"].queryset = managed_theatres(request.user)


class EditShowSerializer(serializers.Serializer):
    """PATCH /api/manage/showtimes/{id}/: fields that change without alerting anyone."""

    price = serializers.DecimalField(
        max_digits=8, decimal_places=2, min_value=1, max_value=5000, required=False
    )
    seats_left = serializers.IntegerField(min_value=1, max_value=1000, required=False)
    screen_name = serializers.CharField(max_length=50, required=False, allow_blank=True)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError(
                "Send at least one of price, seats_left, screen_name."
            )
        return attrs


class StatusChangeSerializer(serializers.Serializer):
    """POST /api/manage/showtimes/{id}/status/."""

    status = serializers.ChoiceField(choices=Status.choices)
    seats_left = serializers.IntegerField(
        min_value=1,
        max_value=1000,
        required=False,
        help_text="Seats on sale again, when reopening a sold-out show.",
    )


class AlertsSummarySerializer(serializers.Serializer):
    events = serializers.ListField(
        child=serializers.CharField(), help_text='Alert types created, e.g. ["sold_out"].'
    )
    notifications = serializers.IntegerField(help_text="How many users were alerted in the app.")


class ShowChangeResultSerializer(serializers.Serializer):
    """The answer to every change: the show now, and the alerts the change sent."""

    showtime = ManagedShowtimeSerializer()
    alerts = AlertsSummarySerializer()

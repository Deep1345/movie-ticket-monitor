"""Serializer for watchlists: validates what users send and shapes what they get back.

Input (POST / PATCH):
    {"city": 3, "movie": 12, "theatre": null, "format": "IMAX_2D",
     "date_from": "2026-12-24", "date_to": "2026-12-26",
     "event_types": ["seats_available", "sold_out"], "is_active": true}
Only "city" is required. Everything else left out (or null / "" / []) means "any".

Output adds: id, created_at, and names for display (city_name, movie_title, theatre_name), so the
UI doesn't need extra requests to show "Dune: Part Three in Chennai".
"""

from rest_framework import serializers

from .models import EventType, Subscription


class SubscriptionSerializer(serializers.ModelSerializer):
    """A watchlist. The owner is never a field: the view sets it from the logged-in user."""

    # Read-only names, taken from the related objects. source="movie.title" follows the foreign
    # key; allow_null=True makes it null (instead of an error) when no movie is chosen.
    # The view loads these objects with select_related, so this adds no extra queries.
    city_name = serializers.CharField(source="city.name", read_only=True)
    movie_title = serializers.CharField(source="movie.title", read_only=True, allow_null=True)
    theatre_name = serializers.CharField(source="theatre.name", read_only=True, allow_null=True)
    # Declared by hand to spell out the rules: a list whose items must be known event types.
    # An unknown value gives a field error, e.g.
    #     {"event_types": {"0": ['"party" is not a valid choice.']}}   (0 = position in the list)
    event_types = serializers.ListField(
        child=serializers.ChoiceField(choices=EventType.choices),
        required=False,
        allow_empty=True,
        help_text="Which changes to alert about. Empty or left out = all of them.",
    )

    class Meta:
        model = Subscription
        fields = [
            "id",
            "city",
            "city_name",
            "movie",
            "movie_title",
            "theatre",
            "theatre_name",
            "format",
            "date_from",
            "date_to",
            "event_types",
            "is_active",
            "created_at",
        ]
        # id and created_at are set by the database, never by the client.
        read_only_fields = ["id", "created_at"]

    def validate_event_types(self, value):
        """Remove duplicates but keep the user's order: ["sold_out", "sold_out"] -> ["sold_out"].

        dict.fromkeys() keeps the first copy of each value, in order (a set() would scramble it).
        """
        return list(dict.fromkeys(value))

    def validate(self, attrs):
        """Rules that involve more than one field.

        On PATCH, `attrs` holds only the fields that were sent. So each rule uses the new value if
        there is one, otherwise the value already saved on the watchlist (self.instance). Without
        this, PATCH {"date_to": <before date_from>} would pass, because date_from wasn't sent.
        """
        city = self.value_of("city", attrs)
        theatre = self.value_of("theatre", attrs)
        date_from = self.value_of("date_from", attrs)
        date_to = self.value_of("date_to", attrs)

        # A dict of {field: message}: each error appears under the field the user has to fix.
        errors = {}
        if date_from and date_to and date_to < date_from:
            errors["date_to"] = "The end date can't be before the start date."
        if theatre is not None and city is not None and theatre.city_id != city.id:
            errors["theatre"] = (
                f"{theatre.name} is not in {city.name}. Pick a theatre in that city."
            )
        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    def value_of(self, field, attrs):
        """The value this field will have after saving: the new one if sent, else the saved one."""
        if field in attrs:
            return attrs[field]
        return getattr(self.instance, field, None)

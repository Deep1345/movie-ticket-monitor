"""Serializer for watchlists: validates what users send and shapes what they get back.

Input (POST / PATCH):
    {"city": 3, "movie": 12, "theatre": null, "format": "IMAX_2D",
     "date_from": "2026-12-24", "date_to": "2026-12-26",
     "event_types": ["seats_available", "sold_out"], "is_active": true, "telegram": true}
Only "city" is required. Everything else left out (or null / "" / []) means "any".

Output adds: id, created_at, and names for display (city_name, movie_title, theatre_name), so the
UI doesn't need extra requests to show "Dune: Part Three in Chennai".
"""

from rest_framework import serializers

from .models import EventType, Subscription

# Each user can have at most this many ACTIVE watchlists (paused ones don't count). Every active
# watchlist is checked against every change event from Day 11, so this keeps that work bounded
# and stops one account from creating thousands.
MAX_ACTIVE_WATCHLISTS = 20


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
            "telegram",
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

        self.check_active_limit(attrs)
        return attrs

    def check_active_limit(self, attrs):
        """Refuse to make a watchlist active when the user already has MAX_ACTIVE_WATCHLISTS.

        Only a watchlist that *becomes* active is checked: a new one (active unless sent with
        "is_active": false), or a paused one being resumed. Pausing, deleting, or editing an
        already active one is always allowed, so a user at the limit is never stuck.

        The error isn't about one field, so it's raised without a field name. The API's error
        handler (core/exceptions.py) then uses it as the error message.
        """
        request = self.context.get("request")
        if request is None:
            return  # used outside a request (e.g. in a unit test): there is no user to count
        will_be_active = attrs.get("is_active", self.instance.is_active if self.instance else True)
        was_active = self.instance is not None and self.instance.is_active
        if not will_be_active or was_active:
            return
        active = Subscription.objects.filter(user=request.user, is_active=True).count()
        if active >= MAX_ACTIVE_WATCHLISTS:
            raise serializers.ValidationError(
                f"You already have {MAX_ACTIVE_WATCHLISTS} active watchlists, the maximum. "
                "Pause or delete one first."
            )

    def value_of(self, field, attrs):
        """The value this field will have after saving: the new one if sent, else the saved one."""
        if field in attrs:
            return attrs[field]
        return getattr(self.instance, field, None)

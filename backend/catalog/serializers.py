"""Serializers: they turn catalogue model objects into JSON for the API.

A ModelSerializer looks at the model to work out each field's type, so we only list which
fields to include. These serializers are read-only: the catalogue is never edited through
the API (data comes from the seed command now, and from the provider on Day 18).

`source`, `external_id` and `updated_at` are left out on purpose. They are internal bookkeeping
for imports, and API clients don't need them.
"""

from rest_framework import serializers

from .models import City, Movie, Showtime, Theatre


class CitySerializer(serializers.ModelSerializer):
    """A city, e.g. {"id": 1, "name": "Bengaluru", "slug": "bengaluru"}."""

    class Meta:
        model = City
        fields = ["id", "name", "slug"]


class CityWithCountsSerializer(CitySerializer):
    """A city plus counts, for /api/cities/: {..., "movie_count": 12, "theatre_count": 6}.

    The counts are not model fields. CityViewSet.get_queryset() calculates them with annotate(),
    so each City object arrives with .movie_count and .theatre_count already set. A separate class
    keeps CitySerializer (nested inside theatres) free of fields its queryset doesn't provide.
    """

    movie_count = serializers.IntegerField(
        read_only=True, help_text="Movies with an upcoming, non-cancelled showtime in this city."
    )
    theatre_count = serializers.IntegerField(read_only=True, help_text="Theatres in this city.")

    class Meta(CitySerializer.Meta):
        fields = [*CitySerializer.Meta.fields, "movie_count", "theatre_count"]


class MovieSerializer(serializers.ModelSerializer):
    """A movie with its basic details. `certificate` is the short code, e.g. "UA".

    `poster_url` is a link to the poster image, or "" when there is no poster.
    """

    class Meta:
        model = Movie
        fields = [
            "id",
            "title",
            "language",
            "certificate",
            "runtime_minutes",
            "release_date",
            "poster_url",
        ]


class TheatreSerializer(serializers.ModelSerializer):
    """A theatre, with its city included (nested) so the client needs no second request.

    `latitude` and `longitude` are plain JSON numbers (e.g. 13.05634), or null when the theatre
    has no known location. The UI uses them to put the theatre on a map.
    """

    # Using another serializer as a field "nests" it: the response contains the whole city
    # object instead of just its id. The view must load cities with select_related("city"),
    # otherwise this would run one extra query per theatre.
    city = CitySerializer(read_only=True)

    class Meta:
        model = Theatre
        fields = ["id", "name", "area", "city", "latitude", "longitude"]


class MovieSummarySerializer(serializers.ModelSerializer):
    """A short version of a movie, for nesting inside a showtime."""

    class Meta:
        model = Movie
        fields = ["id", "title", "certificate", "runtime_minutes", "poster_url"]


class TheatreSummarySerializer(serializers.ModelSerializer):
    """A short version of a theatre, for nesting inside a showtime.

    The city is shown as its slug ("bengaluru") instead of a nested object, to keep it short.
    """

    # SlugRelatedField shows one field of the related object (here City.slug) instead of its id.
    city = serializers.SlugRelatedField(slug_field="slug", read_only=True)

    class Meta:
        model = Theatre
        fields = ["id", "name", "area", "city"]


class ShowtimeSerializer(serializers.ModelSerializer):
    """One showtime with its status and seats left, plus short movie and theatre summaries.

    Notes on the output:
    - start_time is shown in Indian time with its offset, e.g. "2026-12-20T19:45:00+05:30".
    - price is a string, e.g. "250.00". DRF does this for DecimalFields on purpose: a JSON
      number would be read as a float by most clients and could lose precision.
    """

    movie = MovieSummarySerializer(read_only=True)
    theatre = TheatreSummarySerializer(read_only=True)

    class Meta:
        model = Showtime
        fields = [
            "id",
            "start_time",
            "format",
            "language",
            "price",
            "status",
            "seats_left",
            "movie",
            "theatre",
        ]

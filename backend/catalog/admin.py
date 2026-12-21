"""Django admin setup for the catalogue models.

The admin is a ready-made website for browsing and editing database rows, at /admin/.
Each class below tells the admin how to show one model:

- list_display:  the columns on the list page
- list_filter:   the filter sidebar on the right
- search_fields: which fields the search box looks in
"""

from django.contrib import admin

from .models import City, Movie, Showtime, Theatre


@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    """Admin pages for cities."""

    list_display = ["name", "slug", "source", "external_id", "updated_at"]
    list_filter = ["source"]
    search_fields = ["name", "slug"]
    # On the "add city" page, the slug fills itself in as you type the name
    # ("New Delhi" -> "new-delhi").
    prepopulated_fields = {"slug": ["name"]}


@admin.register(Movie)
class MovieAdmin(admin.ModelAdmin):
    """Admin pages for movies."""

    list_display = [
        "title",
        "language",
        "certificate",
        "runtime_minutes",
        "release_date",
        "source",
        "updated_at",
    ]
    list_filter = ["language", "certificate", "source"]
    # search_fields is also required for autocomplete_fields on ShowtimeAdmin (it searches here).
    search_fields = ["title"]
    # Adds clickable year > month > day links above the list.
    date_hierarchy = "release_date"


@admin.register(Theatre)
class TheatreAdmin(admin.ModelAdmin):
    """Admin pages for theatres."""

    list_display = ["name", "area", "city", "has_location", "source", "updated_at"]
    # Filter by city in the sidebar.
    list_filter = ["city", "source"]
    search_fields = ["name", "area", "city__name"]
    # Each row shows its city. Without this, Django runs one extra query per row to fetch the city
    # (the "N+1 queries" problem). With it, the cities are fetched in the same query using a JOIN.
    list_select_related = ["city"]

    # A ✓/✗ column: @admin.display(boolean=True) makes the admin show icons instead of True/False.
    @admin.display(boolean=True, description="On map")
    def has_location(self, theatre):
        """True when the theatre has coordinates, so it appears on the map."""
        return theatre.latitude is not None


@admin.register(Showtime)
class ShowtimeAdmin(admin.ModelAdmin):
    """Admin pages for showtimes, the busiest table in the catalogue."""

    list_display = [
        "movie",
        "theatre",
        "start_time",
        "screen_name",
        "format",
        "language",
        "price",
        "status",
        "seats_left",
    ]
    # "theatre__city" follows the foreign keys: showtime -> theatre -> city.
    list_filter = ["status", "format", "language", "theatre__city"]
    search_fields = ["movie__title", "theatre__name", "screen_name"]
    date_hierarchy = "start_time"
    # The theatre column prints Theatre.__str__, which includes the city,
    # so we JOIN all three tables (showtime, theatre, city) in one query.
    list_select_related = ["movie", "theatre", "theatre__city"]
    # Pick the movie and theatre with a search box instead of a dropdown of every row.
    autocomplete_fields = ["movie", "theatre"]

"""Admin page for giving users theatres to manage."""

from django.contrib import admin

from .models import TheatreManager


@admin.register(TheatreManager)
class TheatreManagerAdmin(admin.ModelAdmin):
    list_display = ["user", "theatre", "city", "created_at"]
    list_filter = ["theatre__city"]
    search_fields = ["user__username", "theatre__name"]
    # Search boxes instead of dropdowns with every user and theatre.
    autocomplete_fields = ["user", "theatre"]
    list_select_related = ["user", "theatre__city"]

    @admin.display(ordering="theatre__city__name")
    def city(self, role):
        return role.theatre.city

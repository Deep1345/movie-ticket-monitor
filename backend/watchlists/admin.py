"""Admin pages for watchlists, mainly for looking at what users have saved while debugging."""

from django.contrib import admin

from .models import Subscription


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    """Admin pages for subscriptions (the API calls them watchlists)."""

    list_display = ["user", "city", "movie", "theatre", "format", "is_active", "created_at"]
    list_filter = ["is_active", "city", "format"]
    search_fields = ["user__username", "movie__title", "theatre__name"]
    # Each row prints user, city, movie and theatre: fetch them in the same query (no N+1).
    list_select_related = ["user", "city", "movie", "theatre"]
    # Search boxes instead of dropdowns listing every user / movie / theatre.
    autocomplete_fields = ["user", "movie", "theatre"]
    readonly_fields = ["created_at"]

"""Filters for /api/notifications/ (django-filter; see catalog/filters.py for how they work)."""

import django_filters

from .models import Notification


class NotificationFilter(django_filters.FilterSet):
    """?unread=true|false and ?after_id=<id>."""

    # Only "true" or "false" are accepted. (django-filter's BooleanFilter silently ignores values
    # it doesn't understand, so ?unread=yes would quietly return everything; here it's a 400.)
    unread = django_filters.ChoiceFilter(
        choices=[("true", "true"), ("false", "false")],
        method="filter_unread",
        help_text="true: only unread notifications; false: only read ones.",
    )
    # WHERE id > 41. Ids only grow, so this means "newer than the one I last saw". The UI uses it
    # to fetch just the new alerts (polling, and catching up after a WebSocket reconnect).
    after_id = django_filters.NumberFilter(
        field_name="id",
        lookup_expr="gt",
        help_text="Only notifications with a larger id (newer) than this.",
    )

    class Meta:
        model = Notification
        fields = ["unread", "after_id"]

    def filter_unread(self, queryset, name, value):
        """?unread=true -> is_read is False; ?unread=false -> is_read is True."""
        return queryset.filter(is_read=(value == "false"))

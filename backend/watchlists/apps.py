"""App configuration for watchlists (a user's saved "alert me about..." rules)."""

from django.apps import AppConfig


class WatchlistsConfig(AppConfig):
    """Tells Django about the `watchlists` app. It is listed in INSTALLED_APPS in settings.py."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "watchlists"

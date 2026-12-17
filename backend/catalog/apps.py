"""App configuration for the catalogue (cities, movies, theatres, showtimes)."""

from django.apps import AppConfig


class CatalogConfig(AppConfig):
    """Tells Django about the `catalog` app. It is listed in INSTALLED_APPS in settings.py."""

    # Use 64-bit integer primary keys for this app's models (safe for large tables).
    default_auto_field = "django.db.models.BigAutoField"
    # The Python package name of the app (the folder name).
    name = "catalog"

"""App configuration for the catalogue (cities, movies, theatres, showtimes)."""

from django.apps import AppConfig


class CatalogConfig(AppConfig):
    """Tells Django about the `catalog` app. It is listed in INSTALLED_APPS in settings.py."""

    # Use 64-bit integer primary keys for this app's models (safe for large tables).
    default_auto_field = "django.db.models.BigAutoField"
    # The Python package name of the app (the folder name).
    name = "catalog"

    def ready(self):
        """Runs once when Django starts: connect the signal handlers that invalidate the cache.

        Imports happen here, not at the top of the file, because models can't be imported
        until Django has loaded every app.
        """
        from django.db.models.signals import post_delete, post_save

        from .models import City, Movie, Showtime, Theatre
        from .signals import catalogue_changed

        for model in (City, Movie, Theatre, Showtime):
            # dispatch_uid stops the same handler from being connected twice.
            post_save.connect(
                catalogue_changed, sender=model, dispatch_uid=f"cache-{model.__name__}"
            )
            post_delete.connect(
                catalogue_changed, sender=model, dispatch_uid=f"cache-del-{model.__name__}"
            )

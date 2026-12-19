"""App configuration for core (project-wide utilities)."""

from django.apps import AppConfig


class CoreConfig(AppConfig):
    """Tells Django about the `core` app. It has no models; it holds shared code like middleware."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "core"

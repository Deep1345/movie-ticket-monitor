"""App configuration for core (project-wide utilities)."""

from django.apps import AppConfig


class CoreConfig(AppConfig):
    """Tells Django about the `core` app. It has no models; it holds shared code like middleware."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "core"

    def ready(self):
        """Runs once at startup: tag every log record with the current request id."""
        from core.logging import install_record_factory

        install_record_factory()

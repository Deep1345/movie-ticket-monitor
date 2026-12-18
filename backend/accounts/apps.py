"""App configuration for accounts (users and authentication)."""

from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """Tells Django about the `accounts` app. It is listed in INSTALLED_APPS in settings.py."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "accounts"

    def ready(self):
        """Runs once when Django starts. Registers our API docs extension (see schema.py)."""
        from . import schema  # noqa: F401  (imported for its side effect of registering)

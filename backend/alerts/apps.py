"""App configuration for alerts: change events and the notifications they create."""

from django.apps import AppConfig


class AlertsConfig(AppConfig):
    """Tells Django about the `alerts` app. It is listed in INSTALLED_APPS in settings.py."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "alerts"

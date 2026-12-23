"""App configuration for theatre_managers: the second role, people who run a theatre (Day 14b)."""

from django.apps import AppConfig


class TheatreManagersConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "theatre_managers"
    verbose_name = "Theatre managers"

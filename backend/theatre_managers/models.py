"""Who manages which theatre.

A user is a *theatre manager* when at least one TheatreManager row links them to a theatre.
There is no separate "role" field: the links are the role. That way one person can run several
theatres, and one theatre can have several managers.

Only an admin creates these rows (Django admin, or `manage.py create_demo_managers`). Users
can't make themselves managers: a manager can cancel shows, which alerts everyone watching them.
"""

from django.conf import settings
from django.db import models

from catalog.models import Theatre


class TheatreManager(models.Model):
    """ "This user may manage this theatre's shows"."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="theatre_roles"
    )
    theatre = models.ForeignKey(Theatre, on_delete=models.CASCADE, related_name="manager_roles")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["theatre__name"]
        constraints = [
            models.UniqueConstraint(fields=["user", "theatre"], name="one_role_per_user_theatre"),
        ]

    def __str__(self):
        return f"{self.user} manages {self.theatre}"

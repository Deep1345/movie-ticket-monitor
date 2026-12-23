"""Create (or update) the demo theatre manager accounts.

    DEMO_MANAGER_PASSWORD=... python manage.py create_demo_managers
    python manage.py create_demo_managers --remove     # delete them again

All demo managers share one password, read from the DEMO_MANAGER_PASSWORD environment
variable (put it in the git-ignored .env). It's never a command-line argument, so it doesn't end
up in your shell history, and never in the code, so it isn't committed.

Running it again is safe: it resets the password, fixes the names, and makes each account manage
exactly the theatres listed below. It refuses to touch an existing account that isn't a theatre
manager already, so it can't take over a real user who happens to have one of these usernames.

Theatres are found by their seed ids (theatre-<city>-<n>, from seed_data), so the same command
works on the local database and on Neon.
"""

import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalog.models import Theatre
from theatre_managers.models import TheatreManager

PASSWORD_VARIABLE = "DEMO_MANAGER_PASSWORD"

# (username, first name, theatres by seed external_id)
DEMO_MANAGERS = [
    ("mumbai.manager", "Rohan", ["theatre-mumbai-1", "theatre-mumbai-4"]),
    ("delhi.manager", "Priya", ["theatre-delhi-1"]),
    ("bengaluru.manager", "Arjun", ["theatre-bengaluru-1"]),
    ("chennai.manager", "Kavya", ["theatre-chennai-1"]),
    ("ahmedabad.manager", "Neha", ["theatre-ahmedabad-1", "theatre-ahmedabad-2"]),
]


class Command(BaseCommand):
    help = (
        "Create or update the demo theatre manager accounts (password from DEMO_MANAGER_PASSWORD)."
    )

    def add_arguments(self, parser):
        parser.add_argument("--remove", action="store_true", help="Delete the demo managers.")

    def handle(self, *args, **options):
        if options["remove"]:
            self.remove()
            return
        password = os.environ.get(PASSWORD_VARIABLE, "")
        if not password:
            raise CommandError(f"Set {PASSWORD_VARIABLE} (e.g. in .env) first.")

        User = get_user_model()
        for username, first_name, theatre_ids in DEMO_MANAGERS:
            theatres = list(
                Theatre.objects.filter(external_id__in=theatre_ids).select_related("city")
            )
            if not theatres:
                self.stdout.write(f"Skipped {username}: none of its theatres exist here.")
                continue
            user = User.objects.filter(username=username).first()
            if user and not user.theatre_roles.exists():
                self.stdout.write(f"Skipped {username}: a normal user already has that name.")
                continue
            user = user or User(username=username)
            try:
                validate_password(password, user)
            except ValidationError as error:
                raise CommandError(f"{PASSWORD_VARIABLE} is too weak: {' '.join(error)}") from None

            with transaction.atomic():
                user.first_name = first_name
                user.email = f"{username}@example.com"
                user.set_password(password)
                user.save()
                user.theatre_roles.exclude(theatre__in=theatres).delete()
                for theatre in theatres:
                    TheatreManager.objects.get_or_create(user=user, theatre=theatre)

            names = "; ".join(f"{t.name}, {t.city.name}" for t in theatres)
            self.stdout.write(f"{username} ({first_name}): {names}")
        self.stdout.write(self.style.SUCCESS(f"Done. Password: the value of {PASSWORD_VARIABLE}."))

    def remove(self):
        usernames = [username for username, _, _ in DEMO_MANAGERS]
        # Only accounts that are managers: never a normal user who has one of these names.
        users = (
            get_user_model()
            .objects.filter(username__in=usernames, theatre_roles__isnull=False)
            .distinct()
        )
        count = users.count()
        for user in users:
            user.delete()
        self.stdout.write(self.style.SUCCESS(f"Removed {count} demo manager(s)."))

"""The project's own User model.

Django ships a built-in User, but its documentation recommends that every new project defines
its own from day one, even if it is identical. Other tables (watchlists, notifications) will point
at the user table. Switching user models after that is very hard, while adding a field to our own
model later is just a normal migration.

settings.AUTH_USER_MODEL = "accounts.User" tells Django (and the admin, login, etc.) to use this.
In other code, never import this class directly to refer to "the user model". Use
settings.AUTH_USER_MODEL in ForeignKeys and get_user_model() elsewhere.
"""

from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """A user account. Same fields as Django's built-in User for now.

    AbstractUser provides: username, password (hashed), email, first_name, last_name,
    is_active, is_staff, is_superuser, date_joined, last_login, groups and permissions.
    """

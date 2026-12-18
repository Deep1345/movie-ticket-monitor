"""Django admin setup for users."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User

# UserAdmin is Django's ready-made admin for users. It knows how to show a password as a hash
# with a "change password" form (instead of a plain text box), and how to edit permissions.
admin.site.register(User, UserAdmin)

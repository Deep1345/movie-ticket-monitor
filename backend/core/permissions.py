"""Custom DRF permission classes.

A permission class answers one question for every request: "may this request go ahead?".
DRF calls has_permission() before the view runs. Returning False gives a 403 (or a 401 when the
user isn't logged in and the authentication scheme can ask them to log in).
"""

from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsStaffOrReadOnly(BasePermission):
    """Anyone may read; only staff users may write.

    - "Safe" methods (GET, HEAD, OPTIONS) only read data, so everyone gets through, even
      visitors who aren't logged in.
    - Everything else (POST, PUT, PATCH, DELETE) changes data, so it needs a logged-in user
      with is_staff=True (the same flag that lets someone into the Django admin).

    Not used by any view yet: it's for the provider/ingestion endpoints on Day 18.
    Usage:  permission_classes = [IsStaffOrReadOnly]
    """

    message = "Only staff users can change this."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        # bool(...) so we always return True/False, never a user object or None.
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)

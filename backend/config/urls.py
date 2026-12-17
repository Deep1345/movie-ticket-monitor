"""Root URL configuration.

The backend is API-first: it serves JSON under /api/ (from Day 2) and the Django admin.
It renders no other HTML pages.
"""

from django.contrib import admin
from django.urls import path

urlpatterns = [
    path("admin/", admin.site.urls),
]

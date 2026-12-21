"""Tests for core.permissions.IsStaffOrReadOnly.

No view uses this permission yet (that comes on Day 18), so the tests call it directly with
requests built by APIRequestFactory, the way DRF itself would.
"""

import pytest
from django.contrib.auth.models import AnonymousUser
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework.views import APIView

from accounts.tests.factories import UserFactory
from core.permissions import IsStaffOrReadOnly

pytestmark = pytest.mark.django_db

READ_METHODS = ["get", "head", "options"]
WRITE_METHODS = ["post", "put", "patch", "delete"]


def allowed(method, user):
    """Ask IsStaffOrReadOnly whether `user` may send a `method` request."""
    request = getattr(APIRequestFactory(), method)("/anything/")
    force_authenticate(request, user=user)
    # Wrapping in a view turns the plain Django request into a DRF Request (with .user set).
    drf_request = APIView().initialize_request(request)
    return IsStaffOrReadOnly().has_permission(drf_request, view=None)


@pytest.mark.parametrize("method", READ_METHODS)
def test_anyone_can_read(method):
    assert allowed(method, AnonymousUser()) is True
    assert allowed(method, UserFactory()) is True


@pytest.mark.parametrize("method", WRITE_METHODS)
def test_visitors_and_normal_users_cannot_write(method):
    assert allowed(method, AnonymousUser()) is False
    assert allowed(method, UserFactory()) is False


@pytest.mark.parametrize("method", WRITE_METHODS)
def test_staff_can_write(method):
    assert allowed(method, UserFactory(is_staff=True)) is True


def test_a_view_using_it_returns_403_with_our_error_format():
    """End to end through a real view: a normal user's POST gets a 403 in the standard format."""

    class StaffWritable(APIView):
        permission_classes = [IsStaffOrReadOnly]

        def get(self, request):
            return Response({"ok": True})

        def post(self, request):  # pragma: no cover - the permission stops it first
            raise AssertionError("should not run")

    factory = APIRequestFactory()
    view = StaffWritable.as_view()

    assert view(factory.get("/x/")).status_code == 200

    request = factory.post("/x/")
    force_authenticate(request, user=UserFactory())
    response = view(request)
    response.render()
    assert response.status_code == 403
    assert response.data["error"]["code"] == "permission_denied"
    assert response.data["error"]["message"] == "Only staff users can change this."

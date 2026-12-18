"""Tests for D03.S1: the custom User model and the API's default authentication and permissions."""

import pytest
from django.contrib.auth import get_user_model
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework.views import APIView

from accounts.models import User
from catalog.views import CityViewSet, MovieViewSet, ShowtimeViewSet, TheatreViewSet


class PrivateByDefaultView(APIView):
    """A throwaway view for these tests, with NO permission_classes of its own.

    It therefore uses the project defaults from settings.REST_FRAMEWORK.
    """

    def get(self, request):
        return Response({"username": request.user.username})


def test_project_uses_the_custom_user_model():
    """get_user_model() is how the rest of the code finds "the user model"."""
    assert get_user_model() is User
    assert User._meta.db_table == "accounts_user"


@pytest.mark.django_db
def test_create_user_stores_a_hashed_password():
    user = User.objects.create_user(username="asha", password="a-strong-password-123")

    # The database never holds the plain password, only a salted hash.
    assert user.password != "a-strong-password-123"
    assert user.password.startswith("pbkdf2_sha256$")
    assert user.check_password("a-strong-password-123")


def test_views_are_private_by_default():
    """A view that doesn't choose its permissions refuses anonymous requests with 401.

    APIRequestFactory builds a request object without going through URLs, so we can test a
    view that isn't routed anywhere. 401 (not DRF's usual 403 for sessions) comes from
    SessionAuthenticationWith401 in accounts/authentication.py.
    """
    request = APIRequestFactory().get("/anything/")

    response = PrivateByDefaultView.as_view()(request)

    assert response.status_code == 401
    assert response["WWW-Authenticate"] == 'Session realm="api"'


def test_views_allow_logged_in_users_by_default():
    request = APIRequestFactory().get("/anything/")
    force_authenticate(request, user=User(username="asha"))  # pretend this user is logged in

    response = PrivateByDefaultView.as_view()(request)

    assert response.status_code == 200
    assert response.data == {"username": "asha"}


@pytest.mark.parametrize("viewset", [CityViewSet, MovieViewSet, TheatreViewSet, ShowtimeViewSet])
def test_catalogue_views_are_explicitly_public(viewset):
    """The catalogue must stay public even though the default is now "logged-in only"."""
    assert viewset.permission_classes == [AllowAny]

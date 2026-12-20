"""Every API error uses one format: {"error": {"code", "message", "fields"}} (core/exceptions.py).

Real endpoints are used where they can produce the error. For 429 and 500, small throwaway views
raise the exception, because no real endpoint is throttled yet (D06.S2) and none should crash.
"""

import json
import logging

import pytest
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.test import RequestFactory
from rest_framework import exceptions
from rest_framework.permissions import AllowAny
from rest_framework.test import APIClient, APIRequestFactory
from rest_framework.views import APIView

from core import views as core_views

pytestmark = pytest.mark.django_db


def error_of(response):
    """The "error" object of a response, after checking the overall shape is exactly right."""
    body = json.loads(response.content)  # works for test-client and plain view responses
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "fields"}
    return body["error"]


def call_view_raising(exc):
    """Run a tiny DRF view that raises `exc`, through DRF's normal error handling."""

    class RaisingView(APIView):
        permission_classes = [AllowAny]

        def get(self, request):
            raise exc

    response = RaisingView.as_view()(APIRequestFactory().get("/api/test/"))
    response.render()
    return response


# --- 400 -----------------------------------------------------------------------------------------


def test_400_field_errors(api_client):
    response = api_client.get("/api/showtimes/", {"format": "8K"})

    assert response.status_code == 400
    error = error_of(response)
    assert error["code"] == "validation_error"
    assert error["message"] == "Some fields are invalid."
    assert "8K is not one of the available choices" in error["fields"]["format"][0]


def test_400_error_not_tied_to_a_field_becomes_the_message():
    response = call_view_raising(exceptions.ValidationError("Pick a date in the future."))

    assert response.status_code == 400
    assert error_of(response) == {
        "code": "validation_error",
        "message": "Pick a date in the future.",
        "fields": {},
    }


def test_400_malformed_json(api_client):
    response = api_client.post(
        "/api/auth/login/", data="{not json", content_type="application/json"
    )

    # The CSRF check runs first for logged-out POSTs in a real browser; APIClient skips CSRF by
    # default, so this reaches the JSON parser.
    assert response.status_code == 400
    assert error_of(response)["code"] == "parse_error"


# --- 401, 403 ------------------------------------------------------------------------------------


def test_401_not_logged_in(api_client):
    response = api_client.get("/api/auth/me/")

    assert response.status_code == 401
    assert response["WWW-Authenticate"] == 'Session realm="api"'  # header kept
    assert error_of(response) == {
        "code": "not_authenticated",
        "message": "Authentication credentials were not provided.",
        "fields": {},
    }


def test_403_missing_csrf_token():
    browser = APIClient(enforce_csrf_checks=True)
    response = browser.post("/api/auth/login/", {"username": "a", "password": "b"}, format="json")

    assert response.status_code == 403
    error = error_of(response)
    assert error["code"] == "permission_denied"
    assert error["message"].startswith("CSRF Failed")


def test_403_from_djangos_own_permission_denied():
    """Plain Django code raises django.core.exceptions.PermissionDenied, not DRF's version.
    It must come out in the same format."""
    response = call_view_raising(DjangoPermissionDenied())

    assert response.status_code == 403
    assert error_of(response) == {
        "code": "permission_denied",
        "message": "You do not have permission to perform this action.",
        "fields": {},
    }


# --- 404, 405 ------------------------------------------------------------------------------------


def test_404_unknown_object(api_client):
    response = api_client.get("/api/movies/999999/")

    assert response.status_code == 404
    assert error_of(response) == {
        "code": "not_found",
        "message": "No Movie matches the given query.",
        "fields": {},
    }


def test_404_invalid_page_number(api_client):
    response = api_client.get("/api/cities/", {"page": 99})

    assert response.status_code == 404
    assert error_of(response)["code"] == "not_found"


def test_404_unknown_api_url_is_json_too(client):
    """A URL no view handles: Django's handler404, which answers JSON under /api/."""
    response = client.get("/api/citys/")

    assert response.status_code == 404
    assert error_of(response) == {"code": "not_found", "message": "Not found.", "fields": {}}


def test_404_outside_the_api_stays_a_web_page(client):
    response = client.get("/admin/no-such-page/")

    assert response.status_code in (302, 404)  # the admin redirects to login first
    assert response["Content-Type"].startswith("text/html")


def test_405_wrong_method(api_client):
    response = api_client.delete("/api/cities/")

    assert response.status_code == 405
    assert error_of(response) == {
        "code": "method_not_allowed",
        "message": 'Method "DELETE" not allowed.',
        "fields": {},
    }


# --- 429 -----------------------------------------------------------------------------------------


def test_429_throttled_keeps_the_retry_after_header():
    response = call_view_raising(exceptions.Throttled(wait=30))

    assert response.status_code == 429
    assert response["Retry-After"] == "30"
    error = error_of(response)
    assert error["code"] == "throttled"
    assert "30 seconds" in error["message"]


# --- 500 -----------------------------------------------------------------------------------------


def test_500_hides_the_details_and_logs_the_traceback(caplog):
    with caplog.at_level(logging.ERROR, logger="core.exceptions"):
        response = call_view_raising(RuntimeError("database password is hunter2"))

    assert response.status_code == 500
    assert error_of(response) == {
        "code": "server_error",
        "message": "Something went wrong on our side. Please try again later.",
        "fields": {},
    }
    assert "hunter2" not in response.content.decode()  # nothing internal leaks to the client
    [record] = caplog.records
    assert record.exc_info[1].args == ("database password is hunter2",)  # but we can debug it


def test_500_in_debug_mode_shows_django_debug_page(settings):
    """While developing, the crash propagates so Django can show its detailed debug page."""
    settings.DEBUG = True

    with pytest.raises(RuntimeError):
        call_view_raising(RuntimeError("boom"))


def test_500_outside_drf_views_is_json_for_api_urls():
    """Django's handler500, e.g. for a crash in middleware."""
    response = core_views.server_error(RequestFactory().get("/api/cities/"))

    assert response.status_code == 500
    assert json.loads(response.content)["error"]["code"] == "server_error"


def test_500_outside_the_api_stays_a_web_page():
    response = core_views.server_error(RequestFactory().get("/admin/"))

    assert response.status_code == 500
    assert response["Content-Type"].startswith("text/html")


# --- Schema --------------------------------------------------------------------------------------


def test_schema_documents_the_error_format(api_client):
    schema = api_client.get("/api/schema/", HTTP_ACCEPT="application/vnd.oai.openapi+json").json()

    assert "Error" in schema["components"]["schemas"]
    me = schema["paths"]["/api/auth/me/"]["get"]["responses"]
    movie = schema["paths"]["/api/movies/{id}/"]["get"]["responses"]
    cities = schema["paths"]["/api/cities/"]["get"]["responses"]
    assert {"400", "401", "403", "429", "500"} <= set(me)  # login required -> 401
    assert "404" in movie  # has an {id} -> 404
    assert "401" not in cities  # public endpoint
    assert me["401"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/Error"
    }

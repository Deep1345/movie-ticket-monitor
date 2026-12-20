"""Tests for the API foundation from D02.S1: the OpenAPI schema, Swagger UI and DRF settings."""

from django.core.management import call_command


def test_schema_endpoint_returns_openapi(client):
    """GET /api/schema/ returns an OpenAPI 3 document describing our API."""
    # Ask for JSON with the Accept header (?format=json is switched off; see URL_FORMAT_OVERRIDE).
    response = client.get("/api/schema/", HTTP_ACCEPT="application/vnd.oai.openapi+json")

    assert response.status_code == 200
    schema = response.json()
    assert schema["openapi"].startswith("3.")
    assert schema["info"]["title"] == "Movie Ticket Monitoring API"


def test_swagger_ui_page_loads(client):
    """GET /api/docs/ returns the Swagger UI HTML page, which loads the schema from /api/schema/."""
    response = client.get("/api/docs/")

    assert response.status_code == 200
    assert b"/api/schema/" in response.content


def test_schema_is_valid_and_has_no_warnings():
    """Same as running `manage.py spectacular --validate --fail-on-warn` in a terminal.

    --validate checks the schema against the OpenAPI specification.
    --fail-on-warn makes any drf-spectacular warning (e.g. a field whose type it can't
    work out) fail this test, so schema problems are caught as soon as they appear.
    """
    call_command("spectacular", "--validate", "--fail-on-warn", "--file", "/dev/null")


def test_swagger_sends_the_current_csrf_cookie(client):
    """ "Try it out" must read the csrftoken cookie on every request, not a token fixed at page
    load: logging in rotates the token, so a fixed one breaks the next POST (e.g. logout)."""
    page = client.get("/api/docs/").content.decode()

    assert "document.cookie.match(/(?:^|; )csrftoken=" in page
    assert 'request.headers["X-CSRFToken"]' in page

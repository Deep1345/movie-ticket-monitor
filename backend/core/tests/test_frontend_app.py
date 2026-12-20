"""Tests for serving the built React app from Django (core/views.py, last URL in urls.py)."""

import pytest

pytestmark = pytest.mark.django_db

INDEX_HTML = "<!doctype html><title>TicketMonitor</title><div id=root></div>"


@pytest.fixture
def built_ui(settings, tmp_path):
    """Pretend `npm run build` has run: point FRONTEND_DIST at a folder with an index.html."""
    (tmp_path / "index.html").write_text(INDEX_HTML)
    settings.FRONTEND_DIST = tmp_path
    return tmp_path


@pytest.mark.parametrize("url", ["/", "/cities/mumbai", "/movies/2?city=bengaluru", "/login"])
def test_every_page_url_gets_the_react_app(client, built_ui, url):
    response = client.get(url)

    assert response.status_code == 200
    assert response.content.decode() == INDEX_HTML
    assert response["Content-Type"] == "text/html; charset=utf-8"
    assert response["Cache-Control"] == "no-cache"  # new deploys show up at once


def test_unknown_api_urls_still_get_the_api_404(client, built_ui):
    """/api/... must never fall through to the web page."""
    response = client.get("/api/no-such-thing/")

    assert response.status_code == 404
    assert INDEX_HTML.encode() not in response.content


@pytest.mark.parametrize("url", ["/admin", "/admin/", "/static/missing.css"])
def test_admin_and_static_urls_are_not_the_react_app(client, built_ui, url):
    response = client.get(url)

    assert INDEX_HTML.encode() not in response.content


def test_api_still_works_next_to_the_ui(client, built_ui):
    assert client.get("/api/cities/").status_code == 200


def test_only_get_and_head_are_allowed(client, built_ui):
    assert client.head("/cities/mumbai").status_code == 200
    assert client.post("/cities/mumbai").status_code == 405


def test_without_a_build_it_explains_what_to_do(client, settings, tmp_path):
    settings.FRONTEND_DIST = tmp_path / "missing"

    response = client.get("/")

    assert response.status_code == 404
    assert "npm run build" in response.content.decode()

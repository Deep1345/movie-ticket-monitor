"""Tests for the catalogue admin pages."""

import pytest

from catalog.tests.factories import ShowtimeFactory, TheatreFactory

pytestmark = pytest.mark.django_db


def test_theatre_list_shows_which_theatres_are_on_the_map(admin_client):
    """The "On map" column shows a ✓ icon for theatres with coordinates and a ✗ for the rest.

    admin_client is a pytest-django fixture: a test client already logged in as a superuser.
    """
    TheatreFactory(name="Mapped", latitude=13.05634, longitude=80.25869)
    TheatreFactory(name="Unmapped")

    response = admin_client.get("/admin/catalog/theatre/")

    assert response.status_code == 200
    html = response.content.decode()
    assert "On map" in html
    # Django's boolean columns render as icon-yes.svg / icon-no.svg images.
    assert html.count("icon-yes.svg") == 1
    assert html.count("icon-no.svg") == 1


def test_showtime_list_shows_and_searches_the_screen_name(admin_client):
    ShowtimeFactory(screen_name="Audi 4")
    ShowtimeFactory(screen_name="Screen 1")

    response = admin_client.get("/admin/catalog/showtime/", {"q": "audi"})

    html = response.content.decode()
    assert response.status_code == 200
    assert "Audi 4" in html
    assert "Screen 1" not in html

"""Tests for the catalogue admin pages."""

import pytest

from catalog.tests.factories import TheatreFactory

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

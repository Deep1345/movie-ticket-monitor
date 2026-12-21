"""Smoke tests for the alerts admin pages: they load, with their filters and search.

admin_client is a pytest-django fixture: a test client logged in as a superuser.
"""

import pytest

from alerts.tests.factories import NotificationFactory

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("page", ["changeevent", "notification"])
def test_list_and_change_pages_load(admin_client, page):
    notification = NotificationFactory()
    obj_id = notification.event_id if page == "changeevent" else notification.id

    listing = admin_client.get(f"/admin/alerts/{page}/", {"q": "x"})
    change = admin_client.get(f"/admin/alerts/{page}/{obj_id}/change/")

    assert listing.status_code == 200
    assert change.status_code == 200


def test_event_list_shows_the_movie(admin_client):
    notification = NotificationFactory()

    html = admin_client.get("/admin/alerts/changeevent/").content.decode()

    assert notification.event.movie.title in html

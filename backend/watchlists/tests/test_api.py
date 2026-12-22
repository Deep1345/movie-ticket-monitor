"""API tests for /api/watchlists/ (D08.S4).

Two rules from the plan are the heart of this file:
- another user's watchlist returns 404 (never 403, never their data);
- invalid data returns field errors, in the standard error format from Day 6.

Most tests log in with client.force_login(user): a real session, but DRF's test client skips the
CSRF check unless asked. test_post_without_csrf_token_is_rejected turns the check on to prove it
works for watchlists too.
"""

from datetime import date

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from accounts.tests.factories import UserFactory
from catalog.tests.factories import CityFactory, MovieFactory, TheatreFactory
from watchlists.models import Subscription
from watchlists.serializers import MAX_ACTIVE_WATCHLISTS
from watchlists.tests.factories import SubscriptionFactory

pytestmark = pytest.mark.django_db

URL = "/api/watchlists/"


def detail_url(watchlist):
    return f"{URL}{watchlist.id}/"


@pytest.fixture
def asha():
    return UserFactory(username="asha")


@pytest.fixture
def ravi():
    return UserFactory(username="ravi")


@pytest.fixture
def chennai():
    return CityFactory(name="Chennai")


@pytest.fixture
def client_for():
    """client_for(user) gives an APIClient logged in as that user (one client per user)."""

    def make(user):
        client = APIClient()
        client.force_login(user)
        return client

    return make


@pytest.fixture
def as_asha(client_for, asha):
    return client_for(asha)


# --- Login required ------------------------------------------------------------------------------


@pytest.mark.parametrize("method", ["get", "post"])
def test_logged_out_users_get_401(api_client, method):
    response = getattr(api_client, method)(URL, {}, format="json")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def test_post_without_csrf_token_is_rejected(asha, chennai):
    """Session login means the browser sends the cookie automatically, so CSRF must be checked."""
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(asha)

    response = client.post(URL, {"city": chennai.id}, format="json")

    assert response.status_code == 403
    assert "CSRF" in response.json()["error"]["message"]
    assert not Subscription.objects.exists()


# --- Create --------------------------------------------------------------------------------------


def test_create_belongs_to_the_logged_in_user(as_asha, asha, chennai):
    movie = MovieFactory(title="King")
    theatre = TheatreFactory(city=chennai, name="PVR Sathyam")
    payload = {
        "city": chennai.id,
        "movie": movie.id,
        "theatre": theatre.id,
        "format": "IMAX_2D",
        "date_from": "2026-12-24",
        "date_to": "2026-12-26",
        "event_types": ["seats_available", "sold_out"],
    }

    response = as_asha.post(URL, payload, format="json")

    assert response.status_code == 201
    body = response.json()
    assert body == {
        "id": body["id"],
        "city": chennai.id,
        "city_name": "Chennai",
        "movie": movie.id,
        "movie_title": "King",
        "theatre": theatre.id,
        "theatre_name": "PVR Sathyam",
        "format": "IMAX_2D",
        "date_from": "2026-12-24",
        "date_to": "2026-12-26",
        "event_types": ["seats_available", "sold_out"],
        "is_active": True,
        "telegram": True,  # on by default (Day 11b)
        "created_at": body["created_at"],
    }
    assert Subscription.objects.get(pk=body["id"]).user == asha


def test_the_owner_cannot_be_chosen_in_the_request(as_asha, asha, ravi, chennai):
    """A "user" field in the body is ignored: you can't create a watchlist in someone's account."""
    response = as_asha.post(URL, {"city": chennai.id, "user": ravi.id}, format="json")

    assert response.status_code == 201
    assert Subscription.objects.get().user == asha


# --- List ----------------------------------------------------------------------------------------


def test_list_shows_only_your_own_watchlists_newest_first(as_asha, asha, ravi):
    older = SubscriptionFactory(user=asha)
    newer = SubscriptionFactory(user=asha)
    SubscriptionFactory(user=ravi)

    body = as_asha.get(URL).json()

    assert body["count"] == 2
    assert [row["id"] for row in body["results"]] == [newer.id, older.id]


def test_list_runs_the_same_number_of_queries_for_1_or_10_watchlists(client_for, asha, ravi):
    """select_related: the names come from JOINs, not one extra query per watchlist."""

    def queries_for(user, how_many):
        city = CityFactory()
        theatre = TheatreFactory(city=city)
        for _ in range(how_many):
            SubscriptionFactory(user=user, city=city, movie=MovieFactory(), theatre=theatre)
        client = client_for(user)
        with CaptureQueriesContext(connection) as queries:
            assert client.get(URL).json()["count"] == how_many
        return len(queries)

    assert queries_for(asha, 1) == queries_for(ravi, 10)


# --- Other users' watchlists: always 404 ---------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "data"),
    [("get", None), ("patch", {"is_active": False}), ("delete", None)],
    ids=["view", "edit", "delete"],
)
def test_another_users_watchlist_returns_404(as_asha, ravi, method, data):
    theirs = SubscriptionFactory(user=ravi, is_active=True)

    response = getattr(as_asha, method)(detail_url(theirs), data, format="json")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    theirs.refresh_from_db()  # still there, unchanged
    assert theirs.is_active is True


def test_404_for_someone_elses_id_looks_the_same_as_for_a_missing_id(as_asha, ravi):
    """Nothing in the response reveals that the other user's id exists."""
    theirs = SubscriptionFactory(user=ravi)

    other = as_asha.get(detail_url(theirs))
    missing = as_asha.get(f"{URL}999999/")

    assert other.status_code == missing.status_code == 404
    assert other.json() == missing.json()


# --- Retrieve, update, delete your own -----------------------------------------------------------


def test_owner_can_view_their_watchlist(as_asha, asha):
    mine = SubscriptionFactory(user=asha)

    response = as_asha.get(detail_url(mine))

    assert response.status_code == 200
    assert response.json()["id"] == mine.id


def test_pause_and_resume_with_patch(as_asha, asha):
    mine = SubscriptionFactory(user=asha)

    paused = as_asha.patch(detail_url(mine), {"is_active": False}, format="json")
    resumed = as_asha.patch(detail_url(mine), {"is_active": True}, format="json")

    assert paused.status_code == resumed.status_code == 200
    assert paused.json()["is_active"] is False
    assert resumed.json()["is_active"] is True


def test_patch_rules_use_the_saved_values(as_asha, asha, chennai):
    mine = SubscriptionFactory(user=asha, city=chennai, date_from=date(2026, 12, 26))

    response = as_asha.patch(detail_url(mine), {"date_to": "2026-12-24"}, format="json")

    assert response.status_code == 400
    assert set(response.json()["error"]["fields"]) == {"date_to"}
    mine.refresh_from_db()
    assert mine.date_to is None


def test_put_is_not_allowed(as_asha, asha, chennai):
    mine = SubscriptionFactory(user=asha, city=chennai)

    response = as_asha.put(detail_url(mine), {"city": chennai.id}, format="json")

    assert response.status_code == 405


def test_owner_can_delete_their_watchlist(as_asha, asha):
    mine = SubscriptionFactory(user=asha)

    response = as_asha.delete(detail_url(mine))

    assert response.status_code == 204
    assert not Subscription.objects.filter(pk=mine.pk).exists()
    assert as_asha.get(detail_url(mine)).status_code == 404


# --- Invalid data: field errors in the standard format -------------------------------------------


def invalid_payloads(chennai):
    """(name, payload, the fields that must have errors)."""
    return [
        ("no city", {}, {"city"}),
        ("unknown city", {"city": 999999}, {"city"}),
        ("unknown movie", {"city": chennai.id, "movie": 999999}, {"movie"}),
        (
            "theatre in another city",
            {"city": chennai.id, "theatre": TheatreFactory().id},
            {"theatre"},
        ),
        (
            "dates backwards",
            {"city": chennai.id, "date_from": "2026-12-26", "date_to": "2026-12-24"},
            {"date_to"},
        ),
        ("not a date", {"city": chennai.id, "date_from": "next friday"}, {"date_from"}),
        ("unknown event type", {"city": chennai.id, "event_types": ["party"]}, {"event_types"}),
        ("unknown format", {"city": chennai.id, "format": "8K"}, {"format"}),
    ]


def test_invalid_data_returns_field_errors(as_asha, chennai):
    for name, payload, fields in invalid_payloads(chennai):
        response = as_asha.post(URL, payload, format="json")

        assert response.status_code == 400, name
        error = response.json()["error"]
        assert error["code"] == "validation_error", name
        assert set(error["fields"]) == fields, name

    assert not Subscription.objects.exists()


def test_watchlists_are_in_the_api_docs(api_client):
    # Ask for JSON with the Accept header (?format= is switched off: it's a showtimes filter).
    schema = api_client.get("/api/schema/", HTTP_ACCEPT="application/vnd.oai.openapi+json").json()
    paths = schema["paths"]

    assert set(paths[URL]) == {"get", "post"}
    assert set(paths[f"{URL}{{id}}/"]) == {"get", "patch", "delete"}


# --- At most 20 active watchlists per user (Day 8 Own-it) ----------------------------------------


@pytest.fixture
def asha_at_the_limit(asha, chennai):
    """Asha with exactly MAX_ACTIVE_WATCHLISTS active watchlists, plus 3 paused ones."""
    SubscriptionFactory.create_batch(MAX_ACTIVE_WATCHLISTS, user=asha, city=chennai)
    return SubscriptionFactory.create_batch(3, user=asha, city=chennai, is_active=False)


def test_creating_one_more_active_watchlist_than_the_limit_is_refused(
    as_asha, asha_at_the_limit, chennai
):
    response = as_asha.post(URL, {"city": chennai.id}, format="json")

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["message"] == (
        "You already have 20 active watchlists, the maximum. Pause or delete one first."
    )
    assert error["fields"] == {}
    assert Subscription.objects.filter(is_active=True).count() == MAX_ACTIVE_WATCHLISTS


def test_paused_watchlists_do_not_count(as_asha, asha, chennai):
    SubscriptionFactory.create_batch(MAX_ACTIVE_WATCHLISTS - 1, user=asha, city=chennai)
    SubscriptionFactory.create_batch(5, user=asha, city=chennai, is_active=False)

    response = as_asha.post(URL, {"city": chennai.id}, format="json")

    assert response.status_code == 201


def test_at_the_limit_a_new_paused_watchlist_is_allowed(as_asha, asha_at_the_limit, chennai):
    response = as_asha.post(URL, {"city": chennai.id, "is_active": False}, format="json")

    assert response.status_code == 201


def test_at_the_limit_resuming_a_paused_one_is_refused(as_asha, asha_at_the_limit):
    paused = asha_at_the_limit[0]

    response = as_asha.patch(detail_url(paused), {"is_active": True}, format="json")

    assert response.status_code == 400
    paused.refresh_from_db()
    assert paused.is_active is False


def test_at_the_limit_active_watchlists_can_still_be_edited_and_paused(
    as_asha, asha, asha_at_the_limit
):
    active = Subscription.objects.filter(user=asha, is_active=True).first()

    edited = as_asha.patch(detail_url(active), {"format": "IMAX_2D"}, format="json")
    paused = as_asha.patch(detail_url(active), {"is_active": False}, format="json")

    assert edited.status_code == paused.status_code == 200


def test_other_users_watchlists_do_not_count(client_for, ravi, chennai):
    SubscriptionFactory.create_batch(MAX_ACTIVE_WATCHLISTS, city=chennai)  # other people's

    response = client_for(ravi).post(URL, {"city": chennai.id}, format="json")

    assert response.status_code == 201


@pytest.mark.django_db
def test_telegram_can_be_switched_off_per_watchlist(api_client):
    """Day 11b: each watchlist says whether its alerts also go to Telegram (on by default)."""
    user = UserFactory()
    watchlist = SubscriptionFactory(user=user)
    api_client.force_authenticate(user)
    url = f"/api/watchlists/{watchlist.id}/"

    assert api_client.get(url).data["telegram"] is True
    response = api_client.patch(url, {"telegram": False}, format="json")
    assert response.status_code == 200
    watchlist.refresh_from_db()
    assert watchlist.telegram is False

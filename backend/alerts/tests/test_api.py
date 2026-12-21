"""API tests for /api/notifications/ (D10.S3).

The rule that matters most: a user only ever sees and changes their OWN notifications. Every
endpoint is checked with two users, Asha and Ravi, who both have notifications.
"""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from accounts.tests.factories import UserFactory
from alerts.models import Notification
from alerts.tests.factories import ChangeEventFactory, NotificationFactory
from catalog.tests.factories import CityFactory, MovieFactory
from watchlists.models import EventType
from watchlists.tests.factories import SubscriptionFactory

pytestmark = pytest.mark.django_db

URL = "/api/notifications/"
COUNT_URL = f"{URL}unread-count/"
READ_ALL_URL = f"{URL}read-all/"


def read_url(notification):
    return f"{URL}{notification.id}/read/"


def notify(user, **kwargs):
    """A notification for `user`, from one of their own watchlists."""
    return NotificationFactory(subscription=SubscriptionFactory(user=user), **kwargs)


@pytest.fixture
def asha():
    return UserFactory(username="asha")


@pytest.fixture
def ravi():
    return UserFactory(username="ravi")


@pytest.fixture
def client_for():
    def make(user):
        client = APIClient()
        client.force_login(user)
        return client

    return make


@pytest.fixture
def as_asha(client_for, asha):
    return client_for(asha)


def ids(response):
    return [row["id"] for row in response.json()["results"]]


# --- Login required ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "url"),
    [("get", URL), ("get", COUNT_URL), ("post", READ_ALL_URL), ("post", f"{URL}1/read/")],
)
def test_logged_out_users_get_401(api_client, method, url):
    response = getattr(api_client, method)(url)

    assert response.status_code == 401


def test_writes_need_the_csrf_token(asha):
    notify(asha)
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(asha)

    response = client.post(READ_ALL_URL)

    assert response.status_code == 403
    assert Notification.objects.filter(is_read=False).count() == 1


# --- Users only see their own notifications ------------------------------------------------------


def test_list_shows_only_your_own_newest_first(as_asha, asha, ravi):
    older, newer = notify(asha), notify(asha)
    notify(ravi)

    response = as_asha.get(URL)

    assert response.status_code == 200
    assert ids(response) == [newer.id, older.id]


def test_unread_count_counts_only_your_own_unread(as_asha, asha, ravi):
    notify(asha)
    notify(asha)
    notify(asha, is_read=True)
    notify(ravi)

    assert as_asha.get(COUNT_URL).json() == {"unread": 2}


def test_reading_someone_elses_notification_returns_404_and_changes_nothing(as_asha, ravi):
    theirs = notify(ravi)

    response = as_asha.post(read_url(theirs))

    assert response.status_code == 404
    theirs.refresh_from_db()
    assert theirs.is_read is False


def test_read_all_marks_only_your_own(as_asha, asha, ravi):
    notify(asha)
    notify(asha)
    notify(asha, is_read=True)
    theirs = notify(ravi)

    response = as_asha.post(READ_ALL_URL)

    assert response.status_code == 200
    assert response.json() == {"marked": 2}  # the already-read one isn't counted
    assert not Notification.objects.filter(user=asha, is_read=False).exists()
    theirs.refresh_from_db()
    assert theirs.is_read is False


# --- Reading -------------------------------------------------------------------------------------


def test_read_marks_one_as_read_and_returns_it(as_asha, asha):
    mine, other = notify(asha), notify(asha)

    response = as_asha.post(read_url(mine))

    assert response.status_code == 200
    assert response.json()["id"] == mine.id
    assert response.json()["is_read"] is True
    mine.refresh_from_db()
    other.refresh_from_db()
    assert (mine.is_read, other.is_read) == (True, False)


def test_read_is_idempotent(as_asha, asha):
    """Retrying (double click, flaky network) is safe: same answer, nothing else changes."""
    mine = notify(asha)

    first = as_asha.post(read_url(mine))
    second = as_asha.post(read_url(mine))

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()


def test_read_all_with_nothing_unread_marks_zero(as_asha, asha):
    notify(asha, is_read=True)

    assert as_asha.post(READ_ALL_URL).json() == {"marked": 0}


# --- Filters -------------------------------------------------------------------------------------


def test_unread_filter(as_asha, asha):
    unread = notify(asha)
    read = notify(asha, is_read=True)

    assert ids(as_asha.get(URL, {"unread": "true"})) == [unread.id]
    assert ids(as_asha.get(URL, {"unread": "false"})) == [read.id]
    assert ids(as_asha.get(URL)) == [read.id, unread.id]


def test_after_id_returns_only_newer_ones(as_asha, asha):
    first, second, third = notify(asha), notify(asha), notify(asha)

    assert ids(as_asha.get(URL, {"after_id": first.id})) == [third.id, second.id]
    assert ids(as_asha.get(URL, {"after_id": third.id})) == []


def test_filters_combine(as_asha, asha):
    first = notify(asha)
    notify(asha, is_read=True)
    newest_unread = notify(asha)

    response = as_asha.get(URL, {"after_id": first.id, "unread": "true"})

    assert ids(response) == [newest_unread.id]


@pytest.mark.parametrize("params", [{"after_id": "abc"}, {"unread": "maybe"}])
def test_invalid_filter_values_are_field_errors(as_asha, params):
    response = as_asha.get(URL, params)

    assert response.status_code == 400
    assert set(response.json()["error"]["fields"]) == set(params)


# --- What a notification looks like --------------------------------------------------------------


def test_a_notification_includes_a_message_and_the_whole_event(as_asha, asha):
    notification = notify(asha)
    event = notification.event

    body = as_asha.get(URL).json()["results"][0]

    assert body["message"] == event.describe()
    assert body["subscription"] == notification.subscription_id
    assert body["event"]["type"] == "seats_available"
    assert body["event"]["type_label"] == "Seats available again"
    assert (body["event"]["old_status"], body["event"]["new_status"]) == ("sold_out", "available")
    assert body["event"]["movie"]["title"] == event.movie.title
    assert body["event"]["theatre"]["name"] == event.theatre.name
    assert body["event"]["city"]["slug"] == event.city.slug
    assert body["event"]["showtime"]["id"] == event.showtime_id


def test_a_new_movie_event_has_no_theatre_or_showtime(as_asha, asha):
    event = ChangeEventFactory(
        type=EventType.NEW_MOVIE_IN_CITY,
        showtime=None,
        theatre=None,
        movie=MovieFactory(title="Dune: Part Three"),
        city=CityFactory(name="Pune"),
        old_status="",
        new_status="",
    )
    notify(asha, event=event)

    body = as_asha.get(URL).json()["results"][0]

    assert body["message"] == "Dune: Part Three · Pune"
    assert body["event"]["theatre"] is None
    assert body["event"]["showtime"] is None


def test_alerts_survive_their_showtime_and_watchlist_being_deleted(as_asha, asha):
    notification = notify(asha)
    notification.event.showtime.delete()
    notification.subscription.delete()

    body = as_asha.get(URL).json()["results"][0]

    assert body["subscription"] is None
    assert body["event"]["showtime"] is None
    assert body["event"]["movie"] is not None


# --- Performance and docs ------------------------------------------------------------------------


def test_list_runs_the_same_number_of_queries_for_1_or_10(client_for, asha, ravi):
    """select_related loads each event with its city, movie, theatre and showtime: no N+1."""

    def queries_for(user, how_many):
        for _ in range(how_many):
            notify(user)
        client = client_for(user)
        with CaptureQueriesContext(connection) as queries:
            assert client.get(URL).json()["count"] == how_many
        return len(queries)

    assert queries_for(asha, 1) == queries_for(ravi, 10)


def test_no_create_update_or_delete_endpoints(as_asha, asha):
    mine = notify(asha)

    assert as_asha.post(URL, {}, format="json").status_code == 405
    assert as_asha.delete(f"{URL}{mine.id}/").status_code == 404  # no detail route at all


def test_notification_endpoints_are_in_the_api_docs(api_client):
    schema = api_client.get("/api/schema/", HTTP_ACCEPT="application/vnd.oai.openapi+json").json()

    assert set(schema["paths"][URL]) == {"get"}
    assert set(schema["paths"][COUNT_URL]) == {"get"}
    assert set(schema["paths"][READ_ALL_URL]) == {"post"}
    assert set(schema["paths"][f"{URL}{{id}}/read/"]) == {"post"}

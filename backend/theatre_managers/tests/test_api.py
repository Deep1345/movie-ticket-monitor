"""Day 14b: the theatre manager API (/api/manage/...)."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.throttling import SimpleRateThrottle

from accounts.tests.factories import UserFactory
from alerts.models import ChangeEvent, Notification, TelegramLink
from alerts.tests.conftest import FakeTelegram
from catalog.models import Showtime
from catalog.tests.factories import MovieFactory, ShowtimeFactory, TheatreFactory, tomorrow_at
from theatre_managers.models import TheatreManager

pytestmark = pytest.mark.django_db

Status = Showtime.Status
SHOWS = "/api/manage/showtimes/"


def status_url(show):
    return f"{SHOWS}{show.id}/status/"


def new_show_body(theatre, movie, **changes):
    body = {
        "theatre": theatre.id,
        "movie": movie.id,
        "start_time": tomorrow_at(21, 30).isoformat(),
        "format": "IMAX_2D",
        "price": "450.00",
        "seats_left": 120,
        "screen_name": "Screen 3",
    }
    return {**body, **changes}


# --- Who gets in ----------------
class TestAccess:
    def test_logged_out_is_401(self, api_client):
        assert api_client.get("/api/manage/theatres/").status_code == 401

    def test_a_normal_user_is_403(self, api_client):
        api_client.force_login(UserFactory())
        response = api_client.get("/api/manage/theatres/")
        assert response.status_code == 403
        assert response.json()["error"]["message"] == "This page is for theatre managers."

    def test_me_says_who_is_a_manager(self, api_client, manager):
        api_client.force_login(manager)
        assert api_client.get("/api/auth/me/").json()["is_theatre_manager"] is True
        api_client.force_login(UserFactory())
        assert api_client.get("/api/auth/me/").json()["is_theatre_manager"] is False

    def test_lists_only_my_theatres(self, client, theatre, show):
        TheatreFactory(name="Someone else's")
        # Another show on the same screen: the screen is still listed once.
        ShowtimeFactory(theatre=theatre, screen_name="Screen 1", start_time=tomorrow_at(10))
        [row] = client.get("/api/manage/theatres/").json()
        assert row["name"] == "PVR Dynamix"
        assert row["city"] == "Mumbai"
        assert row["upcoming_shows"] == 2
        assert row["screens"] == ["Screen 1"]

    def test_another_theatres_show_is_404_for_every_action(self, client):
        other = ShowtimeFactory()  # a theatre this manager doesn't run
        assert client.get(f"{SHOWS}{other.id}/").status_code == 404
        assert client.patch(f"{SHOWS}{other.id}/", {"price": "1"}).status_code == 404
        assert client.post(status_url(other), {"status": "cancelled"}).status_code == 404
        assert client.delete(f"{SHOWS}{other.id}/").status_code == 404
        other.refresh_from_db()
        assert other.status == Status.AVAILABLE

    def test_cannot_add_a_show_to_another_theatre(self, client):
        body = new_show_body(TheatreFactory(), MovieFactory())
        response = client.post(SHOWS, body, format="json")
        assert response.status_code == 400
        assert "theatre" in response.json()["error"]["fields"]
        assert not Showtime.objects.exists()

    def test_listing_another_theatre_gives_nothing(self, client):
        other = ShowtimeFactory()
        assert client.get(SHOWS, {"theatre": other.theatre_id}).json() == []


# --- Listing ----------------
class TestList:
    def test_needs_a_theatre(self, client):
        assert client.get(SHOWS).status_code == 400

    def test_upcoming_shows_only_filtered_by_date(self, client, theatre, show):
        ShowtimeFactory(theatre=theatre, start_time=timezone.now() - timedelta(hours=1))  # started
        day_after = ShowtimeFactory(theatre=theatre, start_time=tomorrow_at(10) + timedelta(days=1))

        all_ids = [row["id"] for row in client.get(SHOWS, {"theatre": theatre.id}).json()]
        assert all_ids == [show.id, day_after.id]

        tomorrow = timezone.localdate() + timedelta(days=1)
        rows = client.get(SHOWS, {"theatre": theatre.id, "date": tomorrow.isoformat()}).json()
        assert [row["id"] for row in rows] == [show.id]
        assert rows[0]["alerts_sent"] == 0
        assert rows[0]["can_delete"] is True

    def test_a_bad_date_is_400(self, client, theatre):
        assert client.get(SHOWS, {"theatre": theatre.id, "date": "tomorrow"}).status_code == 400


# --- Adding a show ----------------
class TestAddShow:
    def test_adds_the_show_and_alerts_watchers(self, client, theatre, watcher):
        movie = MovieFactory(title="Train", language="Hindi")
        ShowtimeFactory(theatre=theatre, movie=movie)  # already showing in the city

        response = client.post(SHOWS, new_show_body(theatre, movie), format="json")

        assert response.status_code == 201
        body = response.json()
        assert body["alerts"] == {"events": ["new_showtime"], "notifications": 1}
        show = Showtime.objects.get(pk=body["showtime"]["id"])
        assert (show.source, show.status, show.seats_left) == ("manager", "available", 120)
        assert show.external_id.startswith("mgr-")
        assert show.language == "Hindi"  # defaults to the movie's language
        assert Notification.objects.get().user == watcher

    def test_a_movies_first_show_in_the_city_also_announces_the_movie(self, client, theatre):
        response = client.post(SHOWS, new_show_body(theatre, MovieFactory()), format="json")
        assert response.json()["alerts"]["events"] == ["new_movie_in_city", "new_showtime"]

    @pytest.mark.parametrize(
        ("start", "message"),
        [
            (lambda: timezone.now() - timedelta(minutes=5), "Pick a time in the future."),
            (lambda: timezone.now() + timedelta(days=31), "up to 30 days ahead"),
        ],
    )
    def test_start_time_must_be_soon_and_in_the_future(self, client, theatre, start, message):
        body = new_show_body(theatre, MovieFactory(), start_time=start().isoformat())
        response = client.post(SHOWS, body, format="json")
        assert response.status_code == 400
        assert message in response.json()["error"]["fields"]["start_time"][0]

    def test_refuses_a_screen_that_is_busy(self, client, theatre, show):
        # `show` runs on Screen 1 from 7:45 pm for 2h30 (the factory movie's runtime).
        body = new_show_body(
            theatre,
            MovieFactory(),
            start_time=tomorrow_at(21, 0).isoformat(),
            screen_name="screen 1",
        )
        response = client.post(SHOWS, body, format="json")
        assert response.status_code == 400
        assert "Screen 1 is busy then" in response.json()["error"]["fields"]["start_time"][0]

    def test_the_same_time_on_another_screen_is_fine(self, client, theatre, show):
        body = new_show_body(
            theatre, MovieFactory(), start_time=show.start_time.isoformat(), screen_name="Screen 2"
        )
        assert client.post(SHOWS, body, format="json").status_code == 201

    def test_a_cancelled_show_does_not_block_its_screen(self, client, theatre, show):
        show.status = Status.CANCELLED
        show.save()
        body = new_show_body(
            theatre, MovieFactory(), start_time=show.start_time.isoformat(), screen_name="Screen 1"
        )
        assert client.post(SHOWS, body, format="json").status_code == 201


# --- Changing the status ----------------
class TestStatus:
    @pytest.mark.parametrize(
        ("start", "new", "event"),
        [
            (Status.AVAILABLE, Status.FILLING_FAST, "filling_fast"),
            (Status.AVAILABLE, Status.SOLD_OUT, "sold_out"),
            (Status.FILLING_FAST, Status.SOLD_OUT, "sold_out"),
            (Status.AVAILABLE, Status.CANCELLED, "cancelled"),
            (Status.SOLD_OUT, Status.CANCELLED, "cancelled"),
        ],
    )
    def test_each_change_alerts_watchers(self, client, show, watcher, start, new, event):
        Showtime.objects.filter(pk=show.pk).update(status=start)

        response = client.post(status_url(show), {"status": new}, format="json")

        assert response.status_code == 200
        assert response.json()["alerts"] == {"events": [event], "notifications": 1}
        assert response.json()["showtime"]["status"] == new
        assert response.json()["showtime"]["alerts_sent"] == 1
        assert Notification.objects.get().event.type == event

    def test_sold_out_sets_seats_to_zero(self, client, show):
        client.post(status_url(show), {"status": "sold_out"}, format="json")
        show.refresh_from_db()
        assert show.seats_left == 0

    def test_reopening_a_sold_out_show_needs_seats(self, client, show, watcher):
        client.post(status_url(show), {"status": "sold_out"}, format="json")

        no_seats = client.post(status_url(show), {"status": "available"}, format="json")
        assert no_seats.status_code == 400
        assert "seats_left" in no_seats.json()["error"]["fields"]

        response = client.post(
            status_url(show), {"status": "available", "seats_left": 12}, format="json"
        )
        assert response.json()["alerts"]["events"] == ["seats_available"]
        show.refresh_from_db()
        assert (show.status, show.seats_left) == ("available", 12)

    def test_filling_fast_back_to_available_alerts_nobody(self, client, show, watcher):
        client.post(status_url(show), {"status": "filling_fast"}, format="json")
        response = client.post(status_url(show), {"status": "available"}, format="json")
        assert response.json()["alerts"] == {"events": [], "notifications": 0}

    def test_the_same_status_again_is_400(self, client, show):
        response = client.post(status_url(show), {"status": "available"}, format="json")
        assert response.status_code == 400
        assert response.json()["error"]["fields"]["status"] == ["The show is already available."]

    def test_cancelling_is_final(self, client, show):
        client.post(status_url(show), {"status": "cancelled"}, format="json")
        response = client.post(status_url(show), {"status": "available"}, format="json")
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "show_locked"

    def test_a_show_that_started_cannot_change(self, client, show):
        Showtime.objects.filter(pk=show.pk).update(start_time=timezone.now() - timedelta(minutes=1))
        response = client.post(status_url(show), {"status": "sold_out"}, format="json")
        assert response.status_code == 409
        show.refresh_from_db()
        assert show.status == Status.AVAILABLE

    def test_no_watchlist_means_no_alert_but_the_change_is_saved(self, client, show):
        response = client.post(status_url(show), {"status": "sold_out"}, format="json")
        assert response.json()["alerts"] == {"events": ["sold_out"], "notifications": 0}

    def test_a_telegram_copy_is_sent(
        self, client, show, watcher, settings, monkeypatch, django_capture_on_commit_callbacks
    ):
        from alerts import telegram

        settings.TELEGRAM_BOT_TOKEN = "123456:test-token"
        settings.TELEGRAM_BOT_USERNAME = "TestAlertsBot"
        fake = FakeTelegram()
        monkeypatch.setattr(telegram, "send_message", fake.send_message)
        TelegramLink.objects.create(
            user=watcher, chat_id=777, is_active=True, linked_at=timezone.now()
        )

        with django_capture_on_commit_callbacks(execute=True):
            client.post(status_url(show), {"status": "sold_out"}, format="json")

        [(chat_id, text, _)] = fake.messages
        assert chat_id == 777
        assert "Sold out" in text


# --- Editing and deleting ----------------
class TestEditAndDelete:
    def test_edit_price_and_seats_alerts_nobody(self, client, show, watcher):
        response = client.patch(
            f"{SHOWS}{show.id}/", {"price": "350.00", "seats_left": 40}, format="json"
        )
        assert response.status_code == 200
        assert response.json()["alerts"] == {"events": [], "notifications": 0}
        show.refresh_from_db()
        assert (str(show.price), show.seats_left) == ("350.00", 40)

    def test_a_sold_out_show_is_reopened_not_edited(self, client, show):
        client.post(status_url(show), {"status": "sold_out"}, format="json")
        response = client.patch(f"{SHOWS}{show.id}/", {"seats_left": 5}, format="json")
        assert response.status_code == 400
        assert "Reopen" in response.json()["error"]["fields"]["seats_left"][0]

    def test_moving_to_a_busy_screen_is_refused(self, client, theatre, show):
        ShowtimeFactory(theatre=theatre, start_time=show.start_time, screen_name="Screen 2")
        response = client.patch(f"{SHOWS}{show.id}/", {"screen_name": "Screen 2"}, format="json")
        assert response.status_code == 400

    def test_an_empty_edit_is_400(self, client, show):
        assert client.patch(f"{SHOWS}{show.id}/", {}, format="json").status_code == 400

    def test_put_is_not_allowed(self, client, show):
        assert client.put(f"{SHOWS}{show.id}/", {}, format="json").status_code == 405

    def test_delete_a_show_nobody_heard_about(self, client, theatre):
        created = client.post(SHOWS, new_show_body(theatre, MovieFactory()), format="json").json()
        show_id = created["showtime"]["id"]
        assert created["alerts"]["notifications"] == 0

        assert client.delete(f"{SHOWS}{show_id}/").status_code == 204
        assert not Showtime.objects.filter(pk=show_id).exists()
        assert not ChangeEvent.objects.filter(showtime_id=show_id).exists()

    def test_a_show_people_were_alerted_about_must_be_cancelled_instead(
        self, client, show, watcher
    ):
        client.post(status_url(show), {"status": "filling_fast"}, format="json")

        response = client.delete(f"{SHOWS}{show.id}/")

        assert response.status_code == 409
        assert response.json()["error"]["code"] == "already_alerted"
        assert Showtime.objects.filter(pk=show.pk).exists()
        assert client.get(f"{SHOWS}{show.id}/").json()["can_delete"] is False


def test_writes_have_their_own_rate_limit(client, show, monkeypatch):
    # monkeypatch, not settings: DRF copies the rates onto the class at import time.
    rates = {**SimpleRateThrottle.THROTTLE_RATES, "manage": "2/min"}
    monkeypatch.setattr(SimpleRateThrottle, "THROTTLE_RATES", rates)
    codes = [
        client.patch(f"{SHOWS}{show.id}/", {"price": "300"}, format="json").status_code
        for _ in range(3)
    ]
    assert codes == [200, 200, 429]
    assert client.get(f"{SHOWS}{show.id}/").status_code == 200  # reading isn't limited by it


def test_a_manager_of_two_theatres_sees_both(api_client):
    user = UserFactory()
    city = TheatreFactory().city
    for name in ("B Theatre", "A Theatre"):
        TheatreManager.objects.create(user=user, theatre=TheatreFactory(name=name, city=city))
    api_client.force_login(user)
    names = [row["name"] for row in api_client.get("/api/manage/theatres/").json()]
    assert names == ["A Theatre", "B Theatre"]

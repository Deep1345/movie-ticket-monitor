"""Sending alerts to Telegram: who gets a copy, grouping, the interval, retries and blocking."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.tests.factories import UserFactory
from alerts import delivery, telegram
from alerts.models import Delivery, Notification, TelegramLink
from alerts.services import ShowtimeData, record_change
from alerts.tests.factories import NotificationFactory
from catalog.models import Showtime
from catalog.tests.factories import MovieFactory, ShowtimeFactory
from watchlists.tests.factories import SubscriptionFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def show():
    return ShowtimeFactory(
        movie__title="King", theatre__name="PVR Sathyam", theatre__city__name="Chennai"
    )


@pytest.fixture
def sell_out(show, django_capture_on_commit_callbacks):
    """Sell the show out through record_change(), running the after-commit sending."""

    def run(at=None):
        data = ShowtimeData.from_showtime(show, status=Showtime.Status.SOLD_OUT, seats_left=0)
        with django_capture_on_commit_callbacks(execute=True):
            return record_change(data, now=at or timezone.now() + timedelta(minutes=1))

    return run


def link(user, chat_id=555):
    return TelegramLink.objects.create(
        user=user, chat_id=chat_id, is_active=True, linked_at=timezone.now()
    )


class TestWhoGetsATelegramCopy:
    def test_a_linked_user_with_telegram_on_gets_a_message(self, show, sell_out, telegram_on):
        user = UserFactory()
        link(user, chat_id=777)
        SubscriptionFactory(user=user, city=show.theatre.city, movie=show.movie)

        sell_out()

        [(chat_id, text, button)] = telegram_on.messages
        assert chat_id == 777
        assert "<b>Sold out</b>" in text
        assert "King · PVR Sathyam, Chennai" in text
        assert "Watchlist: King in Chennai" in text  # says *why* they got it
        assert button == (
            "See shows",
            f"https://tickets.example.com/movies/{show.movie_id}?city={show.theatre.city.slug}",
        )
        sent = Delivery.objects.get()
        assert (sent.status, sent.attempts) == ("sent", 1)
        assert sent.sent_at is not None

    def test_watchlist_with_telegram_off_stays_in_app_only(self, show, sell_out, telegram_on):
        user = UserFactory()
        link(user)
        SubscriptionFactory(user=user, city=show.theatre.city, telegram=False)
        sell_out()
        assert Notification.objects.count() == 1
        assert not Delivery.objects.exists()
        assert telegram_on.messages == []

    def test_a_user_who_has_not_linked_telegram_gets_in_app_only(self, show, sell_out, telegram_on):
        SubscriptionFactory(city=show.theatre.city)
        sell_out()
        assert Notification.objects.count() == 1
        assert not Delivery.objects.exists()

    def test_no_watchlist_match_means_no_telegram_message(self, show, sell_out, telegram_on):
        user = UserFactory()
        link(user)
        SubscriptionFactory(user=user, city=show.theatre.city, movie=MovieFactory())  # another film
        SubscriptionFactory(user=user)  # another city
        sell_out()
        assert not Notification.objects.exists()
        assert not Delivery.objects.exists()
        assert telegram_on.messages == []

    def test_without_a_bot_nothing_is_queued(self, show, sell_out):
        user = UserFactory()
        link(user)
        SubscriptionFactory(user=user, city=show.theatre.city)
        sell_out()
        assert Notification.objects.count() == 1
        assert not Delivery.objects.exists()


class TestGroupingAndInterval:
    def test_several_alerts_at_once_become_one_message(self, show, sell_out, telegram_on):
        user = UserFactory()
        link(user)
        SubscriptionFactory(user=user, city=show.theatre.city)
        SubscriptionFactory(user=user, city=show.theatre.city, movie=show.movie)

        sell_out()

        [text] = telegram_on.texts
        assert text.startswith("<b>2 new alerts</b>")
        assert text.count("Watchlist:") == 2
        assert Delivery.objects.filter(status="sent").count() == 2

    def test_alerts_soon_after_a_message_wait_for_the_interval(self, telegram_on):
        user = UserFactory()
        link(user)
        now = timezone.now()
        first = queued(user)
        delivery.send_pending(now=now)
        second = queued(user)

        assert delivery.send_pending(now=now + timedelta(seconds=60))["waiting"] == 1
        second.refresh_from_db()
        assert second.status == "pending"

        assert delivery.send_pending(now=now + timedelta(seconds=121))["sent"] == 1
        assert len(telegram_on.messages) == 2
        first.refresh_from_db()
        assert first.status == "sent"

    def test_a_long_list_is_cut_short(self, telegram_on):
        user = UserFactory()
        link(user)
        for _ in range(12):
            queued(user)
        delivery.send_pending()
        [text] = telegram_on.texts
        assert "<b>12 new alerts</b>" in text
        assert text.count("Watchlist:") == delivery.MAX_LINES_PER_MESSAGE
        assert "…and 2 more on the website." in text


class TestFailures:
    def test_a_failed_send_is_retried_then_given_up(self, telegram_on):
        user = UserFactory()
        link(user)
        item = queued(user)
        telegram_on.fail_with = telegram.TelegramError("Bad Gateway", status=502)

        for attempt in range(1, delivery.MAX_ATTEMPTS + 1):
            delivery.send_pending()
            item.refresh_from_db()
            assert item.attempts == attempt
        assert item.status == "failed"
        assert item.last_error == "Bad Gateway"

    def test_a_retry_succeeds_later(self, telegram_on):
        user = UserFactory()
        link(user)
        item = queued(user)
        telegram_on.fail_with = telegram.TelegramError("Network error: timed out")
        delivery.send_pending()
        telegram_on.fail_with = None
        delivery.send_pending()
        item.refresh_from_db()
        assert (item.status, item.attempts, item.last_error) == ("sent", 2, "")

    def test_a_blocked_bot_unlinks_the_user_and_skips(self, telegram_on):
        user = UserFactory()
        tg = link(user)
        item = queued(user)
        telegram_on.fail_with = telegram.TelegramError("Forbidden: bot was blocked", status=403)

        delivery.send_pending()

        tg.refresh_from_db()
        item.refresh_from_db()
        assert tg.is_active is False
        assert item.status == "skipped"

    def test_a_watchlist_deleted_before_sending_is_skipped(self, telegram_on):
        user = UserFactory()
        link(user)
        item = queued(user)
        item.notification.subscription.delete()
        delivery.send_pending()
        item.refresh_from_db()
        assert item.status == "skipped"
        assert telegram_on.messages == []

    def test_sending_twice_does_not_send_twice(self, telegram_on):
        user = UserFactory()
        link(user)
        queued(user)
        delivery.send_pending()
        delivery.send_pending()
        assert len(telegram_on.messages) == 1


class TestMessage:
    def test_text_from_users_and_data_is_escaped(self, telegram_on):
        user = UserFactory()
        link(user)
        notification = NotificationFactory(
            user=user, subscription__user=user, event__showtime__movie__title="<b>Bold</b> & Co"
        )
        text, _ = delivery.build_message([notification])
        assert "&lt;b&gt;Bold&lt;/b&gt; &amp; Co" in text

    def test_no_button_for_a_local_site(self, telegram_on, settings):
        settings.SITE_URL = "http://localhost:5173"
        notification = NotificationFactory()
        assert delivery.build_message([notification])[1] is None


def queued(user):
    """A pending Telegram delivery for one of the user's own notifications."""
    notification = NotificationFactory(user=user, subscription__user=user)
    return Delivery.objects.create(notification=notification, channel="telegram")

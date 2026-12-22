"""Linking a Telegram chat: the connect link, the webhook, /start, /stop and blocking."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.tests.factories import UserFactory
from alerts import delivery
from alerts.models import Delivery, TelegramLink
from alerts.tests.factories import NotificationFactory

pytestmark = pytest.mark.django_db

WEBHOOK = reverse("telegram-webhook")
SECRET_HEADER = "HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN"


def message(text, chat_id=555, chat_type="private"):
    """A Telegram update for a text message, shaped like the real thing (only the fields we use)."""
    return {"update_id": 1, "message": {"text": text, "chat": {"id": chat_id, "type": chat_type}}}


def post_update(api_client, update, secret="test-webhook-secret"):
    return api_client.post(WEBHOOK, update, format="json", **{SECRET_HEADER: secret})


@pytest.fixture
def webhook(api_client, django_capture_on_commit_callbacks):
    """POST an update with the right secret, running the after-commit replies."""

    def send(update, secret="test-webhook-secret"):
        with django_capture_on_commit_callbacks(execute=True):
            return post_update(api_client, update, secret)

    return send


def linked_user(chat_id=555):
    user = UserFactory()
    TelegramLink.objects.create(
        user=user, chat_id=chat_id, is_active=True, linked_at=timezone.now()
    )
    return user


class TestConnectEndpoint:
    def test_gives_a_one_time_t_me_link(self, api_client, telegram_on):
        user = UserFactory()
        api_client.force_authenticate(user)
        response = api_client.post(reverse("telegram-connect"))

        assert response.status_code == 200
        link = TelegramLink.objects.get(user=user)
        assert response.data["url"] == f"https://t.me/TestAlertsBot?start={link.connect_code}"
        assert len(link.connect_code) >= 32
        assert not link.is_active  # not linked until Start is pressed

    def test_a_new_link_replaces_the_old_code(self, api_client, telegram_on):
        user = UserFactory()
        api_client.force_authenticate(user)
        first = api_client.post(reverse("telegram-connect")).data["url"]
        second = api_client.post(reverse("telegram-connect")).data["url"]
        assert first != second
        assert TelegramLink.objects.count() == 1

    def test_without_a_bot_it_says_so(self, api_client):
        api_client.force_authenticate(UserFactory())
        response = api_client.post(reverse("telegram-connect"))
        assert response.status_code == 503
        assert response.data["error"]["code"] == "telegram_unavailable"
        assert api_client.get(reverse("telegram-status")).data["enabled"] is False

    @pytest.mark.parametrize("name", ["telegram-status", "telegram-connect", "telegram-disconnect"])
    def test_needs_login(self, api_client, telegram_on, name):
        method = api_client.get if name == "telegram-status" else api_client.post
        assert method(reverse(name)).status_code == 401


class TestWebhookSecurity:
    @pytest.mark.parametrize("secret", ["", "wrong-secret"])
    def test_a_call_without_the_right_secret_is_refused(self, api_client, telegram_on, secret):
        response = post_update(api_client, message("/start x"), secret=secret)
        assert response.status_code == 403

    def test_refused_when_no_secret_is_configured(self, api_client, telegram_on, settings):
        settings.TELEGRAM_WEBHOOK_SECRET = ""
        assert post_update(api_client, message("/start x"), secret="").status_code == 403


class TestStart:
    def test_start_with_a_valid_code_links_the_chat(self, api_client, telegram_on, webhook):
        user = UserFactory(username="asha")
        url, _ = delivery.start_linking(user)
        code = url.rsplit("=", 1)[1]

        response = webhook(message(f"/start {code}", chat_id=777))

        assert response.status_code == 200
        link = TelegramLink.objects.get(user=user)
        assert (link.chat_id, link.is_active, link.connect_code) == (777, True, None)
        assert link.linked_at is not None
        [(chat_id, text, _)] = telegram_on.messages
        assert chat_id == 777
        assert "Connected to TicketMonitor as asha" in text

        api_client.force_authenticate(user)
        assert api_client.get(reverse("telegram-status")).data["linked"] is True

    def test_a_code_works_only_once(self, telegram_on, webhook):
        url, _ = delivery.start_linking(UserFactory())
        code = url.rsplit("=", 1)[1]
        webhook(message(f"/start {code}", chat_id=1))
        webhook(message(f"/start {code}", chat_id=2))  # someone else with the same link

        assert TelegramLink.objects.get().chat_id == 1
        assert "expired or was already used" in telegram_on.texts[-1]

    def test_an_expired_code_does_not_link(self, telegram_on, webhook):
        user = UserFactory()
        url, _ = delivery.start_linking(user, now=timezone.now() - timedelta(minutes=16))
        webhook(message(f"/start {url.rsplit('=', 1)[1]}"))
        assert not TelegramLink.objects.get(user=user).is_active

    def test_start_without_a_code_explains_how_to_connect(self, telegram_on, webhook):
        webhook(message("/start"))
        assert "Account page" in telegram_on.texts[0]
        assert not TelegramLink.objects.exists()

    def test_group_chats_are_ignored(self, telegram_on, webhook):
        url, _ = delivery.start_linking(UserFactory())
        webhook(message(f"/start {url.rsplit('=', 1)[1]}", chat_type="group"))
        assert not TelegramLink.objects.get().is_active
        assert telegram_on.messages == []


class TestUnlinking:
    def test_stop_unlinks_and_skips_waiting_alerts(self, telegram_on, webhook):
        user = linked_user(chat_id=555)
        waiting = Delivery.objects.create(
            notification=NotificationFactory(user=user, subscription__user=user),
            channel="telegram",
        )
        webhook(message("/stop", chat_id=555))

        assert not TelegramLink.objects.get(user=user).is_active
        waiting.refresh_from_db()
        assert waiting.status == "skipped"
        assert "Disconnected" in telegram_on.texts[0]

    def test_blocking_the_bot_unlinks(self, telegram_on, webhook):
        user = linked_user(chat_id=555)
        blocked = {
            "update_id": 2,
            "my_chat_member": {"chat": {"id": 555}, "new_chat_member": {"status": "kicked"}},
        }
        webhook(blocked)
        assert not TelegramLink.objects.get(user=user).is_active

    def test_disconnect_endpoint(self, api_client, telegram_on):
        user = linked_user()
        api_client.force_authenticate(user)
        response = api_client.post(reverse("telegram-disconnect"))
        assert response.data["linked"] is False
        link = TelegramLink.objects.get(user=user)
        assert (link.is_active, link.chat_id) == (False, None)

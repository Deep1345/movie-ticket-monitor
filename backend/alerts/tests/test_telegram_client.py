"""The Bot API client (alerts/telegram.py) and the Telegram management commands."""

import io
import json
import urllib.error
from datetime import date

import pytest
from django.core.management import CommandError, call_command

from alerts import telegram
from watchlists.tests.factories import SubscriptionFactory


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def urlopen(monkeypatch, settings):
    """Replace the network: record requests and answer with `answers` (a body or an exception)."""
    settings.TELEGRAM_BOT_TOKEN = "123456:secret-token"
    calls = []

    class Opener:
        answer = {"ok": True, "result": {"id": 1}}

        def __call__(self, request, timeout):
            calls.append((request.full_url, json.loads(request.data)))
            if isinstance(self.answer, Exception):
                raise self.answer
            return FakeResponse(json.dumps(self.answer).encode())

    opener = Opener()
    opener.calls = calls
    monkeypatch.setattr("alerts.telegram.urllib.request.urlopen", opener)
    return opener


def http_error(code, body):
    return urllib.error.HTTPError(
        "https://api.telegram.org/bot123456:secret-token/sendMessage",
        code,
        "error",
        {},
        io.BytesIO(json.dumps(body).encode()),
    )


class TestClient:
    def test_send_message_posts_json_to_the_bot_api(self, urlopen):
        telegram.send_message(42, "<b>Hi</b>", button=("Open", "https://example.com"))
        [(url, payload)] = urlopen.calls
        assert url == "https://api.telegram.org/bot123456:secret-token/sendMessage"
        assert payload["chat_id"] == 42
        assert payload["parse_mode"] == "HTML"
        assert payload["reply_markup"] == {
            "inline_keyboard": [[{"text": "Open", "url": "https://example.com"}]]
        }

    def test_errors_carry_telegrams_reason_but_never_the_token(self, urlopen):
        urlopen.answer = http_error(
            429, {"ok": False, "description": "Too Many Requests", "parameters": {"retry_after": 7}}
        )
        with pytest.raises(telegram.TelegramError) as caught:
            telegram.call("sendMessage", {})
        error = caught.value
        assert (error.status, error.description, error.retry_after) == (429, "Too Many Requests", 7)
        assert "secret-token" not in str(error)
        assert error.__cause__ is None and error.__suppress_context__

    def test_403_means_blocked(self, urlopen):
        urlopen.answer = http_error(403, {"ok": False, "description": "Forbidden"})
        with pytest.raises(telegram.TelegramError) as caught:
            telegram.call("sendMessage", {})
        assert caught.value.blocked

    def test_network_errors_become_telegram_errors(self, urlopen):
        urlopen.answer = urllib.error.URLError("timed out")
        with pytest.raises(telegram.TelegramError, match="Network error: timed out"):
            telegram.call("getMe")

    def test_without_a_token_nothing_is_called(self, settings):
        settings.TELEGRAM_BOT_TOKEN = ""
        with pytest.raises(telegram.TelegramError, match="isn't configured"):
            telegram.call("getMe")


class TestWebhookCommand:
    def test_registers_the_url_with_our_secret(self, urlopen, settings):
        settings.TELEGRAM_WEBHOOK_SECRET = "s3cret"
        out = io.StringIO()
        call_command(
            "telegram_webhook", "--url", "https://x.example/api/telegram/webhook/", stdout=out
        )
        [(url, payload)] = urlopen.calls
        assert url.endswith("/setWebhook")
        assert payload["secret_token"] == "s3cret"
        assert payload["allowed_updates"] == ["message", "my_chat_member"]
        assert "Webhook set" in out.getvalue()

    @pytest.mark.parametrize(
        ("url", "secret", "message"),
        [
            ("http://x.example/hook/", "s3cret", "only calls https"),
            ("https://x.example/hook/", "", "TELEGRAM_WEBHOOK_SECRET"),
        ],
    )
    def test_refuses_bad_setups(self, urlopen, settings, url, secret, message):
        settings.TELEGRAM_WEBHOOK_SECRET = secret
        with pytest.raises(CommandError, match=message):
            call_command("telegram_webhook", "--url", url)
        assert urlopen.calls == []

    def test_needs_a_token(self):
        with pytest.raises(CommandError, match="TELEGRAM_BOT_TOKEN"):
            call_command("telegram_webhook", "--info")


@pytest.mark.django_db
def test_send_telegram_without_a_bot_says_so():
    out = io.StringIO()
    call_command("send_telegram", stdout=out)
    assert "isn't configured" in out.getvalue()


@pytest.mark.django_db
class TestWatchlistSummary:
    def test_names_everything_that_was_chosen(self):
        sub = SubscriptionFactory(
            city__name="Chennai",
            movie=None,
            format="IMAX_2D",
            date_from=date(2026, 12, 24),
            date_to=date(2026, 12, 26),
        )
        assert sub.summary() == "Any movie in Chennai · IMAX 2D · 24 Dec–26 Dec"

    def test_one_open_ended_date(self):
        sub = SubscriptionFactory(city__name="Pune", date_to=date(2026, 12, 26))
        assert sub.summary() == "Any movie in Pune · until 26 Dec"


@pytest.mark.django_db
def test_telegram_poll_handles_each_update_and_moves_the_offset(monkeypatch, telegram_on):
    """One round of telegram_poll: fetch updates, hand each to handle_update, return the offset."""
    from alerts.management.commands.telegram_poll import Command

    handled = []
    updates = [{"update_id": 10, "message": {}}, {"update_id": 11, "message": {}}]
    monkeypatch.setattr(telegram, "call", lambda method, payload=None, **kw: updates)
    monkeypatch.setattr("alerts.delivery.handle_update", handled.append)

    command = Command(stdout=io.StringIO())
    assert command.poll_once(offset=None) == 12  # "next time, start after update 11"
    assert handled == updates


@pytest.mark.django_db
def test_telegram_poll_keeps_going_after_an_error(monkeypatch, telegram_on):
    from alerts.management.commands.telegram_poll import Command

    def fail(*args, **kwargs):
        raise telegram.TelegramError("Network error: timed out")

    monkeypatch.setattr(telegram, "call", fail)
    command = Command(stdout=io.StringIO(), stderr=io.StringIO())
    assert command.poll_once(offset=5) == 5  # same offset: the updates are fetched again

"""Fixtures for the Telegram tests."""

import pytest

from alerts import telegram


class FakeTelegram:
    """Stands in for alerts.telegram.send_message: records messages instead of sending them.

    Set `.fail_with` to a TelegramError to make the next sends fail.
    """

    def __init__(self):
        self.messages = []  # (chat_id, text, button)
        self.fail_with = None

    def send_message(self, chat_id, text, *, button=None):
        if self.fail_with:
            raise self.fail_with
        self.messages.append((chat_id, text, button))
        return {"message_id": len(self.messages)}

    @property
    def texts(self):
        return [text for _, text, _ in self.messages]


@pytest.fixture
def telegram_on(settings, monkeypatch):
    """Telegram configured (fake token, bot name and secret), with sending replaced by a fake."""
    settings.TELEGRAM_BOT_TOKEN = "123456:test-token"
    settings.TELEGRAM_BOT_USERNAME = "TestAlertsBot"
    settings.TELEGRAM_WEBHOOK_SECRET = "test-webhook-secret"
    settings.TELEGRAM_MIN_INTERVAL_SECONDS = 120
    settings.SITE_URL = "https://tickets.example.com"
    fake = FakeTelegram()
    monkeypatch.setattr(telegram, "send_message", fake.send_message)
    return fake

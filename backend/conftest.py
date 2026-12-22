"""Test fixtures shared by every app (pytest loads conftest.py files automatically).

Fixtures here are available to all tests under backend/. App-specific ones live in each app's
tests/conftest.py.
"""

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient


@pytest.fixture
def api_client():
    """DRF's test client. It sends requests to the API without running a real server."""
    return APIClient()


@pytest.fixture(autouse=True)
def clear_cache():
    """Empty the cache before every test (autouse: no test needs to ask for it).

    Throttle counters live in the cache. Without this, requests from earlier tests would count
    towards the limits in later ones, and tests would fail depending on their order.
    """
    cache.clear()


@pytest.fixture(autouse=True)
def no_real_telegram(monkeypatch, settings):
    """Tests never talk to the real Telegram, even if your .env has a bot token.

    Telegram is switched off by default (no token). Tests that need it use the `telegram_on`
    fixture in alerts/tests/conftest.py, which also replaces the network call with a fake.
    """
    settings.TELEGRAM_BOT_TOKEN = ""
    settings.TELEGRAM_BOT_USERNAME = ""
    settings.TELEGRAM_WEBHOOK_SECRET = ""

    def refuse(*args, **kwargs):
        raise AssertionError("A test tried to call the real Telegram API.")

    monkeypatch.setattr("alerts.telegram.urllib.request.urlopen", refuse)

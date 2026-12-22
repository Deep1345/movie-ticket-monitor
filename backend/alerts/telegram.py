"""A very small client for the Telegram Bot API: plain HTTPS requests with JSON.

    send_message(chat_id, "<b>Sold out</b> ...", button=("See shows", "https://..."))
    call("setWebhook", {"url": "...", "secret_token": "..."})

Only Python's standard library (urllib), so no new dependency. Every method is
POST https://api.telegram.org/bot<TOKEN>/<method> with a JSON body, and every answer looks like
{"ok": true, "result": ...} or {"ok": false, "error_code": 403, "description": "..."}.
Docs: https://core.telegram.org/bots/api

The token is a password: it is only ever part of the URL we call, and never part of an error
message, a log line or a database row.
"""

import json
import logging
import urllib.error
import urllib.request

from django.conf import settings

logger = logging.getLogger(__name__)

API_URL = "https://api.telegram.org"
TIMEOUT_SECONDS = 10


class TelegramError(Exception):
    """A call to Telegram failed. `status` is Telegram's error code (None for network errors)."""

    def __init__(self, description, status=None, retry_after=None):
        super().__init__(description)
        self.description = description
        self.status = status
        self.retry_after = retry_after  # seconds to wait, when Telegram says "too many requests"

    @property
    def blocked(self):
        """403: the user blocked the bot (or deleted their account). Retrying won't help."""
        return self.status == 403


def is_configured():
    """True if a bot token is set. Without one, Telegram is switched off everywhere."""
    return bool(settings.TELEGRAM_BOT_TOKEN)


def call(method, payload=None, *, timeout=TIMEOUT_SECONDS):
    """Call one Bot API method and return its "result". Raises TelegramError on any failure."""
    if not is_configured():
        raise TelegramError("Telegram isn't configured (no TELEGRAM_BOT_TOKEN).")

    url = f"{API_URL}/bot{settings.TELEGRAM_BOT_TOKEN}/{method}"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload or {}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.load(response)
    except urllib.error.HTTPError as error:
        # Telegram explains errors in a JSON body, e.g. 403 "Forbidden: bot was blocked by the
        # user". str(error) would include the URL, and so the token, so build our own message.
        body = _json_or_empty(error)
        params = body.get("parameters") or {}
        raise TelegramError(
            body.get("description") or f"HTTP {error.code}",
            status=error.code,
            retry_after=params.get("retry_after"),
        ) from None
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        # Network trouble: DNS, refused connection, timeout. Worth retrying later.
        reason = getattr(error, "reason", error)
        raise TelegramError(f"Network error: {reason}") from None

    if not body.get("ok"):
        raise TelegramError(body.get("description", "Unknown error"), status=body.get("error_code"))
    return body.get("result")


def send_message(chat_id, text, *, button=None):
    """Send a message. `text` is Telegram HTML (<b>, <i>, <a>); escape anything users wrote.

    `button` is an optional (label, url) pair shown under the message.
    """
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "link_preview_options": {"is_disabled": True},
    }
    if button:
        label, url = button
        payload["reply_markup"] = {"inline_keyboard": [[{"text": label, "url": url}]]}
    return call("sendMessage", payload)


def _json_or_empty(error):
    try:
        return json.loads(error.read() or b"{}")
    except (ValueError, OSError):
        return {}

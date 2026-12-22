"""Telegram delivery: linking a user's Telegram chat, and sending their alerts there.

Telegram never decides *what* to send. It only delivers Notifications that alerts/services.py
already created for the user's own matching watchlists, so in-app and Telegram always show the
same alerts (docs/alerts-design.md, "The rule").

    Linking     start_linking(user) -> t.me link     handle_update(update) <- Telegram webhook
                disconnect(user)
    Sending     queue_deliveries(event)   inside record_change(): one pending Delivery per
                                          notification that should also go to Telegram
                send_pending(user_ids)    after commit: one grouped message per user
"""

import html
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from . import telegram
from .models import Delivery, Notification, TelegramLink

logger = logging.getLogger(__name__)

# How long the code in a "Connect Telegram" link stays valid.
CONNECT_CODE_LIFETIME = timedelta(minutes=15)
# After this many failed tries, a delivery is marked failed and left alone.
MAX_ATTEMPTS = 5
# At most this many alerts are listed in one message; the rest are counted ("and 3 more").
MAX_LINES_PER_MESSAGE = 10

Status = Delivery.Status
TELEGRAM = Delivery.Channel.TELEGRAM


class TelegramNotConfigured(Exception):
    """The server has no bot token or bot username, so linking isn't possible."""


# ---------------------------------------------------------------------------------------------
# Linking
# ---------------------------------------------------------------------------------------------
def start_linking(user, *, now=None):
    """Make a new one-time code for `user` and return (t.me link, expiry time).

    The user opens the link, Telegram shows our bot with a Start button, and pressing it sends
    "/start <code>" to our webhook (handle_update). A new code replaces any older one, so only
    the most recent link works.
    """
    if not (telegram.is_configured() and settings.TELEGRAM_BOT_USERNAME):
        raise TelegramNotConfigured
    now = now or timezone.now()
    link, _ = TelegramLink.objects.get_or_create(user=user)
    # 24 random bytes -> 32 URL-safe characters (letters, digits, - and _), which is what
    # Telegram allows in a start parameter. Unguessable, so the code alone proves the account.
    link.connect_code = secrets.token_urlsafe(24)
    link.code_expires_at = now + CONNECT_CODE_LIFETIME
    link.save(update_fields=["connect_code", "code_expires_at"])
    url = f"https://t.me/{settings.TELEGRAM_BOT_USERNAME}?start={link.connect_code}"
    return url, link.code_expires_at


def disconnect(user):
    """Stop sending this user's alerts to Telegram, and forget their chat id."""
    with transaction.atomic():
        link = TelegramLink.objects.select_for_update().filter(user=user).first()
        if link is None:
            return
        link.is_active = False
        link.chat_id = None
        link.connect_code = None
        link.save(update_fields=["is_active", "chat_id", "connect_code"])
        _skip_pending(user.id, "Telegram was disconnected.")


def handle_update(update, *, now=None):
    """Act on one update Telegram sent to our webhook (or that telegram_poll fetched).

    Understood:
    - "/start <code>" in a private chat: link that chat to the code's user;
    - "/stop": unlink this chat;
    - the user blocking the bot (a "my_chat_member" update with status "kicked"): unlink.
    Anything else is ignored. Replies are sent after the database work is committed.
    """
    now = now or timezone.now()

    member = update.get("my_chat_member")
    if member:
        if (member.get("new_chat_member") or {}).get("status") == "kicked":
            _unlink_chat(member["chat"]["id"], "The user blocked the bot.")
        return

    message = update.get("message") or {}
    chat = message.get("chat") or {}
    text = (message.get("text") or "").strip()
    if chat.get("type") != "private" or not text.startswith("/"):
        return

    command, _, argument = text.partition(" ")
    command = command.split("@")[0]  # "/start@OurBot" is the same as "/start"
    if command == "/start":
        reply = _link_chat(chat["id"], argument.strip(), now)
    elif command == "/stop":
        _unlink_chat(chat["id"], "The user sent /stop.")
        reply = (
            "Disconnected. You won't get alerts here any more. Reconnect from your Account page."
        )
    else:
        reply = "This bot only sends your TicketMonitor alerts. Manage them on the website."
    transaction.on_commit(lambda: _reply(chat["id"], reply))


def _link_chat(chat_id, code, now):
    """Link `chat_id` to the user whose connect code this is. Returns the reply to send."""
    if not code:
        return "To connect, open your Account page on TicketMonitor and press Connect Telegram."
    with transaction.atomic():
        link = (
            TelegramLink.objects.select_for_update()
            .select_related("user")
            .filter(connect_code=code, code_expires_at__gt=now)
            .first()
        )
        if link is None:
            return (
                "This link has expired or was already used. "
                "Press Connect Telegram on your Account page to get a new one."
            )
        link.chat_id = chat_id
        link.is_active = True
        link.linked_at = now
        link.connect_code = None  # one-time: the same link can't be used again
        link.code_expires_at = None
        link.save()
    logger.info("Telegram linked for user %s", link.user_id)
    return (
        f"Connected to TicketMonitor as {html.escape(link.user.username)}. "
        "Alerts from your watchlists will arrive here. Send /stop to disconnect."
    )


def _unlink_chat(chat_id, reason):
    """Deactivate every link to this chat (normally one) and skip their waiting messages."""
    with transaction.atomic():
        links = list(
            TelegramLink.objects.select_for_update().filter(chat_id=chat_id, is_active=True)
        )
        for link in links:
            link.is_active = False
            link.save(update_fields=["is_active"])
            _skip_pending(link.user_id, reason)
    if links:
        logger.info("Telegram unlinked for users %s: %s", [link.user_id for link in links], reason)


def _skip_pending(user_id, reason):
    Delivery.objects.filter(
        channel=TELEGRAM, status=Status.PENDING, notification__user_id=user_id
    ).update(status=Status.SKIPPED, last_error=reason)


def _reply(chat_id, text):
    """Best effort: a failed reply must never break the webhook (Telegram would resend it)."""
    try:
        telegram.send_message(chat_id, text)
    except telegram.TelegramError as error:
        logger.warning("Telegram reply failed: %s", error.description)


# ---------------------------------------------------------------------------------------------
# Sending
# ---------------------------------------------------------------------------------------------
def queue_deliveries(event):
    """Create a pending Telegram Delivery for each of `event`'s notifications that should also
    go to Telegram. Returns the ids of the users concerned (to send to after the commit).

    Called by record_change() inside its transaction, after the notifications exist. A
    notification qualifies when its watchlist still exists and has telegram on, and its user
    has an active TelegramLink. Everything else stays in-app only.
    """
    if not telegram.is_configured():
        return set()
    rows = Notification.objects.filter(
        event=event,
        subscription__telegram=True,
        user__telegram_link__is_active=True,
    ).values_list("id", "user_id")
    deliveries = [Delivery(notification_id=nid, channel=TELEGRAM) for nid, _ in rows]
    Delivery.objects.bulk_create(deliveries, ignore_conflicts=True)
    return {user_id for _, user_id in rows}


def send_pending_after_commit(user_ids):
    """Run send_pending(user_ids) once the current transaction has committed.

    on_commit: if the transaction is rolled back, nothing is sent, and the database work isn't
    kept waiting on Telegram. Errors are logged, never raised: the alerts are already saved.
    """
    if not user_ids:
        return

    def send():
        try:
            send_pending(user_ids=user_ids)
        except Exception:
            logger.exception("Sending Telegram alerts failed; they stay pending.")

    transaction.on_commit(send)


def send_pending(*, user_ids=None, now=None):
    """Send every user's pending Telegram deliveries, one grouped message per user.

    `user_ids` limits it to those users (None = everyone with something pending). A user who
    got a message in the last TELEGRAM_MIN_INTERVAL_SECONDS is left for a later run, so a burst
    of changes becomes one message instead of many. Returns counts for the caller to print.
    """
    if not telegram.is_configured():
        return {}
    now = now or timezone.now()
    pending = Delivery.objects.filter(channel=TELEGRAM, status=Status.PENDING)
    if user_ids is not None:
        pending = pending.filter(notification__user_id__in=user_ids)
    users = pending.values_list("notification__user_id", flat=True).distinct()

    totals = {"messages": 0, "sent": 0, "waiting": 0, "skipped": 0, "retry": 0, "failed": 0}
    for user_id in sorted(set(users)):
        for key, count in _send_to_user(user_id, now).items():
            totals[key] += count
    return totals


def _send_to_user(user_id, now):
    """Send one user's pending deliveries as one message. Returns counts by outcome."""
    with transaction.atomic():
        # The lock on the user's TelegramLink row is what stops two senders (two processes, or
        # a retry overlapping a new alert) from sending the same deliveries twice: the second
        # one waits here, then finds nothing pending. It does mean the lock is held while we
        # call Telegram (up to 10 seconds), but it only blocks this one user's sending.
        link = TelegramLink.objects.select_for_update().filter(user_id=user_id).first()
        deliveries = list(
            Delivery.objects.filter(
                channel=TELEGRAM, status=Status.PENDING, notification__user_id=user_id
            )
            .select_related(
                "notification__event__city",
                "notification__event__movie",
                "notification__event__theatre",
                "notification__event__showtime",
                "notification__subscription__city",
                "notification__subscription__movie",
                "notification__subscription__theatre",
            )
            .order_by("id")
        )
        if not deliveries:
            return {}
        if link is None or not link.is_active or link.chat_id is None:
            _mark(deliveries, Status.SKIPPED, "Telegram isn't linked any more.")
            return {"skipped": len(deliveries)}

        # A watchlist deleted, or switched to in-app only, since the alert was queued.
        stale = [d for d in deliveries if not _still_wanted(d)]
        if stale:
            _mark(stale, Status.SKIPPED, "The watchlist was deleted or its Telegram is off.")
            deliveries = [d for d in deliveries if d not in stale]
            if not deliveries:
                return {"skipped": len(stale)}

        if _sent_recently(user_id, now):
            return {"waiting": len(deliveries), "skipped": len(stale)}

        text, button = build_message([d.notification for d in deliveries])
        for delivery in deliveries:
            delivery.attempts += 1
        try:
            telegram.send_message(link.chat_id, text, button=button)
        except telegram.TelegramError as error:
            return {**_handle_failure(link, deliveries, error), "skipped": len(stale)}

        _mark(deliveries, Status.SENT, "", sent_at=now)
        return {"messages": 1, "sent": len(deliveries), "skipped": len(stale)}


def _still_wanted(delivery):
    subscription = delivery.notification.subscription
    return subscription is not None and subscription.telegram


def _sent_recently(user_id, now):
    interval = timedelta(seconds=settings.TELEGRAM_MIN_INTERVAL_SECONDS)
    last = Delivery.objects.filter(
        channel=TELEGRAM, status=Status.SENT, notification__user_id=user_id
    ).aggregate(last=Max("sent_at"))["last"]
    return last is not None and now - last < interval


def _handle_failure(link, deliveries, error):
    """Blocked: unlink and skip everything. Otherwise: retry later, up to MAX_ATTEMPTS."""
    message = error.description[:300]
    if error.blocked:
        link.is_active = False
        link.save(update_fields=["is_active"])
        _mark(deliveries, Status.SKIPPED, message)
        logger.info("Telegram: user %s blocked the bot; unlinked.", link.user_id)
        return {"skipped": len(deliveries)}

    logger.warning("Telegram send to user %s failed: %s", link.user_id, message)
    retry = [d for d in deliveries if d.attempts < MAX_ATTEMPTS]
    give_up = [d for d in deliveries if d.attempts >= MAX_ATTEMPTS]
    _mark(retry, Status.PENDING, message)
    _mark(give_up, Status.FAILED, message)
    return {"retry": len(retry), "failed": len(give_up)}


def _mark(deliveries, status, error, sent_at=None):
    for delivery in deliveries:
        delivery.status = status
        delivery.last_error = error
        delivery.sent_at = sent_at
    Delivery.objects.bulk_update(deliveries, ["status", "last_error", "sent_at", "attempts"])


# ---------------------------------------------------------------------------------------------
# The message
# ---------------------------------------------------------------------------------------------
def build_message(notifications):
    """The Telegram text (HTML) and optional button for a list of notifications.

    One alert:                       Several alerts:
        <b>Sold out</b>                  <b>3 new alerts</b>
        King · PVR Sathyam, ...          • <b>Sold out</b>: King · PVR Sathyam, ...
        Watchlist: King in Chennai         Watchlist: King in Chennai
                                         ...
    Every line names the watchlist that matched, so the user knows why they got it.
    """
    shown = notifications[:MAX_LINES_PER_MESSAGE]
    if len(notifications) == 1:
        n = notifications[0]
        text = "\n".join(
            [
                f"<b>{html.escape(n.event.get_type_display())}</b>",
                html.escape(n.event.describe()),
                f"<i>Watchlist: {html.escape(n.subscription.summary())}</i>",
            ]
        )
        return text, _button("See shows", _movie_path(n.event))

    lines = [f"<b>{len(notifications)} new alerts</b>", ""]
    for n in shown:
        lines.append(
            f"• <b>{html.escape(n.event.get_type_display())}</b>: "
            f"{html.escape(n.event.describe())}\n"
            f"  <i>Watchlist: {html.escape(n.subscription.summary())}</i>"
        )
    hidden = len(notifications) - len(shown)
    if hidden:
        lines.append(f"…and {hidden} more on the website.")
    return "\n".join(lines), _button("Open TicketMonitor", "/watchlists")


def _movie_path(event):
    return f"/movies/{event.movie_id}?city={event.city.slug}" if event.movie_id else "/watchlists"


def _button(label, path):
    """A link button to the website. Telegram refuses non-public addresses like localhost,
    so locally (SITE_URL=http://localhost:5173) messages simply come without a button."""
    if not settings.SITE_URL.startswith("https://"):
        return None
    return label, f"{settings.SITE_URL}{path}"

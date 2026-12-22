"""Tell Telegram where to send updates for our bot (run once per deployment address).

    python manage.py telegram_webhook --url https://movie-ticket-monitor.onrender.com/api/telegram/webhook/
    python manage.py telegram_webhook --info      # what Telegram has now, and its last error
    python manage.py telegram_webhook --delete    # stop the webhook (e.g. to use telegram_poll)

Needs TELEGRAM_BOT_TOKEN and TELEGRAM_WEBHOOK_SECRET. The secret is sent to Telegram here, and
Telegram sends it back on every call; the webhook view refuses calls without it.
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from alerts import telegram

# Only the updates handle_update() understands: messages (/start, /stop) and the bot being
# blocked or unblocked.
ALLOWED_UPDATES = ["message", "my_chat_member"]


class Command(BaseCommand):
    help = "Register, inspect or remove the Telegram webhook."

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--url", help="The public https URL of /api/telegram/webhook/.")
        group.add_argument("--info", action="store_true", help="Show the current webhook.")
        group.add_argument("--delete", action="store_true", help="Remove the webhook.")

    def handle(self, *args, **options):
        if not telegram.is_configured():
            raise CommandError("Set TELEGRAM_BOT_TOKEN first.")
        try:
            if options["info"]:
                info = telegram.call("getWebhookInfo")
                self.stdout.write(f"URL: {info.get('url') or '(none)'}")
                self.stdout.write(f"Pending updates: {info.get('pending_update_count', 0)}")
                if info.get("last_error_message"):
                    self.stdout.write(f"Last error: {info['last_error_message']}")
                return
            if options["delete"]:
                telegram.call("deleteWebhook")
                self.stdout.write(self.style.SUCCESS("Webhook removed."))
                return
            self.set_webhook(options["url"])
        except telegram.TelegramError as error:
            raise CommandError(f"Telegram said: {error.description}") from None

    def set_webhook(self, url):
        if not url.startswith("https://"):
            raise CommandError("Telegram only calls https:// URLs.")
        if not settings.TELEGRAM_WEBHOOK_SECRET:
            raise CommandError("Set TELEGRAM_WEBHOOK_SECRET first (any long random string).")
        telegram.call(
            "setWebhook",
            {
                "url": url,
                "secret_token": settings.TELEGRAM_WEBHOOK_SECRET,
                "allowed_updates": ALLOWED_UPDATES,
            },
        )
        self.stdout.write(self.style.SUCCESS(f"Webhook set: Telegram will POST updates to {url}"))

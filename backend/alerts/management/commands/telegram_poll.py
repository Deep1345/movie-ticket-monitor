"""Run the Telegram bot on your own computer, without a public URL. For local development.

    python manage.py telegram_poll

A webhook needs Telegram to reach us over the internet, which localhost can't offer. Instead,
this command keeps asking Telegram "anything new?" (getUpdates, waiting up to 25 seconds per
ask) and hands each update to the same handle_update() the webhook uses. Between asks it also
sends any waiting alerts. Stop it with Ctrl+C.

Telegram allows only one of the two at a time, so this removes the webhook first. Run
telegram_webhook --url ... again before relying on the live site.
"""

from django.core.management.base import BaseCommand, CommandError

from alerts import delivery, telegram
from alerts.management.commands.telegram_webhook import ALLOWED_UPDATES


class Command(BaseCommand):
    help = "Fetch Telegram updates by polling (local development) and send waiting alerts."

    def handle(self, *args, **options):
        if not telegram.is_configured():
            raise CommandError("Set TELEGRAM_BOT_TOKEN first.")
        telegram.call("deleteWebhook")
        self.stdout.write("Polling Telegram. Press Start in the bot, or Ctrl+C to stop.")
        offset = None
        try:
            while True:
                offset = self.poll_once(offset)
        except KeyboardInterrupt:
            self.stdout.write("\nStopped.")

    def poll_once(self, offset):
        """Handle one batch of updates and return the next offset."""
        try:
            updates = telegram.call(
                "getUpdates",
                {"offset": offset, "timeout": 25, "allowed_updates": ALLOWED_UPDATES},
                timeout=35,
            )
        except telegram.TelegramError as error:
            self.stderr.write(f"Telegram: {error.description}")
            return offset
        for update in updates:
            delivery.handle_update(update)
            # The offset tells Telegram which updates we've handled, so they aren't sent again.
            offset = update["update_id"] + 1
            self.stdout.write(f"Handled update {update['update_id']}")
        sent = delivery.send_pending()
        if sent.get("messages"):
            self.stdout.write(f"Sent {sent['messages']} message(s).")
        return offset

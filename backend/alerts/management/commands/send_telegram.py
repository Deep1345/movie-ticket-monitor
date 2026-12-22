"""Send Telegram alerts that are waiting: held back by the per-user interval, or to retry.

    python manage.py send_telegram              # once
    python manage.py send_telegram --loop 30    # every 30 seconds until Ctrl+C

Most alerts go out by themselves right after they're created. This picks up the rest. On Day 19
a Celery Beat schedule will run the same send_pending() every minute instead.
"""

import time

from django.core.management.base import BaseCommand

from alerts import delivery


class Command(BaseCommand):
    help = "Send pending Telegram alerts (grouped, one message per user)."

    def add_arguments(self, parser):
        parser.add_argument("--loop", type=int, metavar="SECONDS", help="Repeat every SECONDS.")

    def handle(self, *args, **options):
        try:
            while True:
                totals = delivery.send_pending()
                if not totals:
                    self.stdout.write("Telegram isn't configured (no TELEGRAM_BOT_TOKEN).")
                    return
                self.stdout.write(
                    "Messages {messages}: {sent} alerts sent, {waiting} waiting, {retry} to retry, "
                    "{failed} failed, {skipped} skipped.".format(**totals)
                )
                if not options["loop"]:
                    return
                time.sleep(options["loop"])
        except KeyboardInterrupt:
            self.stdout.write("\nStopped.")

"""Deliver pending events to their listeners, once or continuously."""
import time

from django.core.management.base import BaseCommand

from siliconie.kernel.events import deliver


class Command(BaseCommand):
    help = "Deliver pending events from the outbox to their listeners."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Deliver what is pending, then stop.")
        parser.add_argument("--interval", type=float, default=1.0, help="Seconds to wait when nothing is pending.")

    def handle(self, *args, once=False, interval=1.0, **options):
        while True:
            done = deliver()
            if once:
                self.stdout.write(f"Delivered {done} events.")
                return
            if not done:
                time.sleep(interval)

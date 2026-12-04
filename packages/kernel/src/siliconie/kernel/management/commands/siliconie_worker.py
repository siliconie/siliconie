"""Run due jobs and deliver pending events, once or continuously."""
import time

from django.core.management.base import BaseCommand

from siliconie.kernel.events import deliver
from siliconie.kernel.jobs import run_due


class Command(BaseCommand):
    help = "Run due jobs and deliver pending events."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Do what is due now, then stop.")
        parser.add_argument("--interval", type=float, default=1.0, help="Seconds to wait when nothing is due.")

    def handle(self, *args, once=False, interval=1.0, **options):
        while True:
            jobs, events = run_due(), deliver()
            if once:
                self.stdout.write(f"Ran {jobs} jobs and delivered {events} events.")
                return
            if not jobs and not events:
                time.sleep(interval)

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
        parser.add_argument("--only", default="", help="Run only jobs whose operation starts with one of these "
                            "(comma separated), and deliver no events.")
        parser.add_argument("--skip", default="", help="Leave jobs whose operation starts with one of these "
                            "(comma separated) to other workers.")

    def handle(self, *args, once=False, interval=1.0, only="", skip="", **options):
        only_ = tuple(p.strip() for p in only.split(",") if p.strip())
        skip_ = tuple(p.strip() for p in skip.split(",") if p.strip())
        while True:
            jobs = run_due(only=only_, skip=skip_)
            events = 0 if only_ else deliver()  # one kind of worker delivers events
            if once:
                self.stdout.write(f"Ran {jobs} jobs and delivered {events} events.")
                return
            if not jobs and not events:
                time.sleep(interval)

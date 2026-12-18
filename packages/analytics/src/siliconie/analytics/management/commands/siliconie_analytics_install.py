"""Schedule analytics' nightly counting, pairing and pruning. Safe to run again."""
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from siliconie.kernel import jobs

from ...interface.jobs import NIGHTLY


class Command(BaseCommand):
    help = "Schedule analytics' nightly job."

    def handle(self, *args, **options):
        from siliconie.container.interface import api as containers

        root = containers.root()
        if root is None:
            raise CommandError("There is no root container yet: run siliconie_container_install first.")
        with transaction.atomic():
            jobs.schedule(NIGHTLY, container=root.id, key="analytics:nightly", every=timedelta(days=1),
                          max_attempts=3)
        self.stdout.write("Analytics' nightly job is scheduled.")

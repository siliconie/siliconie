"""Write the platform roles the installed packages suggest, and schedule the daily expiry of assignments. Safe to
run again; run it after every upgrade."""
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from siliconie.kernel import jobs, registry

from ...application import roles


class Command(BaseCommand):
    help = "Write the platform roles and schedule the expiry of assignments."

    def handle(self, *args, **options):
        directory = registry.one("kernel.container_directory")
        from siliconie.container.interface import api as containers

        root = containers.root()
        if root is None or directory.resolve(root.id) is None:
            raise CommandError("There is no root container yet: run siliconie_container_install first.")
        with transaction.atomic():
            codes = roles.sync()
            jobs.schedule("authority.assignment.expire", container=root.id, key="authority:expire",
                          every=timedelta(days=1), max_attempts=3)
        self.stdout.write(f"Platform roles: {', '.join(codes)}.")

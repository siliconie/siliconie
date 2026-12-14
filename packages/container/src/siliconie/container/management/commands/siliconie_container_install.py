"""Set up the container tree: every kind installed packages declare as a type (``platform`` and ``organisation``
among them), and the platform's root container. Safe to run again: what exists is left as it is."""
from django.core.management.base import BaseCommand
from django.db import transaction

from siliconie.kernel.isolation import system_context

from ...application import containers, kinds
from ...application.ports import store


class Command(BaseCommand):
    help = "Make the platform's root container and the kinds it needs."

    def add_arguments(self, parser):
        parser.add_argument("--name", default="Platform", help="The root container's name.")

    def handle(self, *args, name, **options):
        with transaction.atomic():
            added = kinds.sync()
            if added:
                self.stdout.write(f"Added the kinds {', '.join(added)}.")
            roots = [c for c in store().containers.roots() if c.kind == "platform"]
            if roots:
                self.stdout.write(f"The root container is {roots[0].id}.")
                return
            with system_context() as ctx:
                root = containers.create(ctx, kind="platform", name=name, parent=None, slug="platform",
                                         visibility="private")
        self.stdout.write(f"Made the root container {root.id}.")

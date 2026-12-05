"""Set up the container tree: the ``platform`` and ``organisation`` kinds, and the platform's root container.
Safe to run again: what exists is left as it is."""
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
            kinds.ensure("platform", "Platform", can_be_root=True, isolates=True, package="container",
                         defaults={"container.join_on_sign_up": True})
            kinds.ensure("organisation", "Organisation", can_be_root=True, isolates=True, package="container")
            roots = [c for c in store().containers.roots() if c.kind == "platform"]
            if roots:
                self.stdout.write(f"The root container is {roots[0].id}.")
                return
            with system_context() as ctx:
                root = containers.create(ctx, kind="platform", name=name, parent=None, slug="platform",
                                         visibility="private")
        self.stdout.write(f"Made the root container {root.id}.")

"""Give someone a role, as the system: how the first platform administrator is made.

    manage.py siliconie_authority_grant <person id> super_admin

A person who is not yet a member of the container, such as one made with siliconie_identity_invite, is
added as a member first."""
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from siliconie.kernel import KernelError
from siliconie.kernel.isolation import system_context

from ...application import assignments, roles
from ...application.ports import ref


class Command(BaseCommand):
    help = "Give a person a role in a container (the root by default)."

    def add_arguments(self, parser):
        parser.add_argument("person", type=UUID)
        parser.add_argument("role")
        parser.add_argument("--container", type=UUID, default=None)

    def handle(self, *args, person, role, container, **options):
        from siliconie.container.interface import api as containers

        target = container or (containers.root().id if containers.root() else None)
        if target is None:
            raise CommandError("There is no root container yet.")
        try:
            with transaction.atomic(), system_context(target) as ctx:
                joined = containers.admit(ctx, target, person)
                where = ref(target)
                a = assignments.grant(ctx, person, where, roles.by_code(role, where), origin="grant")
        except KernelError as exc:
            raise CommandError(f"Refused: {getattr(exc, 'code', '') or exc}") from None
        if joined:
            self.stdout.write(f"Added {person} as a member of {target}.")
        self.stdout.write(f"Granted {role} in {target} (assignment {a.id}).")

"""Import containers from the old platform. The old database is a Django database alias (``--database``) that
this command only reads."""
from django.core.management.base import BaseCommand, CommandError
from django.db import connections

from ...application import directory
from ...infrastructure.legacy import Importer


class Command(BaseCommand):
    help = "Import kinds, containers, memberships, invitations, join requests and templates from the old platform."

    def add_arguments(self, parser):
        parser.add_argument("--database", required=True,
                            help="The alias, in DATABASES, of the old platform's database.")

    def handle(self, *args, database, **options):
        if database not in connections:
            raise CommandError(f"{database!r} is not in DATABASES")
        report = Importer(database).run()
        directory.changed()
        for line in report.lines():
            self.stdout.write(line)

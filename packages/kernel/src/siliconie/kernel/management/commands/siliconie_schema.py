import json

from django.core.management.base import BaseCommand

from siliconie.kernel.describe import describe


class Command(BaseCommand):
    help = "Print the JSON Schema of every operation clients can call."

    def add_arguments(self, parser):
        parser.add_argument("packages", nargs="*", help="only these packages")

    def handle(self, *args, packages, **options):
        self.stdout.write(json.dumps(describe(packages or None), indent=2, sort_keys=True))

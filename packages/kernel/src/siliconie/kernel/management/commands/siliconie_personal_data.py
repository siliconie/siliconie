import json

from django.core.management.base import BaseCommand

from siliconie.kernel.pipeline import Request, execute


class Command(BaseCommand):
    help = "Export or erase a person's data in one container, as the system actor (the request is audited)."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=["export", "erase"])
        parser.add_argument("--container", required=True)
        parser.add_argument("--person", required=True)

    def handle(self, *args, action, container, person, **options):
        response = execute(Request(operation=f"kernel.personal_data.{action}", input={"id": person},
                                   container=container, channel="command"), system=True)
        self.stdout.write(json.dumps(response.data, indent=2, sort_keys=True))

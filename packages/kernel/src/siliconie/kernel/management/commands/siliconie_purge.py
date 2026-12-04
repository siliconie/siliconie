from django.core.management.base import BaseCommand

from siliconie.kernel.data import purge_deleted


class Command(BaseCommand):
    help = "Remove, for good, records deleted longer ago than kernel.deleted_retention."

    def handle(self, *args, **options):
        self.stdout.write(f"purged {purge_deleted()} records")

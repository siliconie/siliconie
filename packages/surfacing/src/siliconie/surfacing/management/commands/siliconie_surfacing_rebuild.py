"""Read every listed thing again and weigh it again: repairs the search after a restore or an outage."""
from django.core.management.base import BaseCommand
from django.db import transaction


class Command(BaseCommand):
    help = "Refresh every listing from what it lists, and its score."

    def handle(self, *args, **options):
        from siliconie.surfacing.application import listings
        from siliconie.surfacing.application.ports import store

        after, total = None, 0
        while True:
            found = store().listings.all_ids(after, 500)
            for x in found:
                with transaction.atomic():
                    listings.refresh(x.source_type, x.source_id)
                    listings.rescore(x.id)
            total += len(found)
            if len(found) < 500:
                break
            after = found[-1].id
        self.stdout.write(f"Refreshed {total} listings.")

"""Re-encrypt every secret with the current (first) master key, after a new key was put first."""
from django.core.management.base import BaseCommand

from siliconie.kernel.contracts import registry


class Command(BaseCommand):
    help = "Re-encrypt every stored secret with the current master key."

    def handle(self, *args, **options):
        store = registry.one("kernel.secret_store")
        if not hasattr(store, "reseal"):
            self.stderr.write("The active secret store manages its own keys.")
            return
        self.stdout.write(f"Re-sealed {store.reseal()} secrets.")

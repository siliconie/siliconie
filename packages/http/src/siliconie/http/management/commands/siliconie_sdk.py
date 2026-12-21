"""Write the TypeScript (or, with ``--dart``, the Dart) SDK description of every operation clients can call.

    manage.py siliconie_sdk --out web/packages/sdk/src/operations.ts
    manage.py siliconie_sdk --out operations.ts --check     # fail when the file is out of date
    manage.py siliconie_sdk --dart --out lib/sdk/generated/operations.dart
"""
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from siliconie.http.interface.api import dart_sdk, typescript_sdk


class Command(BaseCommand):
    help = "Write TypeScript types (or a Dart client) for every operation, from kernel.operations.describe."

    def add_arguments(self, parser):
        parser.add_argument("--out", help="the file to write; standard output when left out")
        parser.add_argument("--package", action="append", dest="packages", help="only this package (repeatable)")
        parser.add_argument("--audience", help="only operations offered to this audience")
        parser.add_argument("--dart", action="store_true", help="write the Dart SDK instead of TypeScript")
        parser.add_argument("--check", action="store_true", help="fail when --out differs from what would be written")

    def handle(self, *args, out=None, packages=None, audience=None, check=False, dart=False, **options):
        text = (dart_sdk if dart else typescript_sdk)(packages=packages, audience=audience)
        if not out:
            self.stdout.write(text, ending="")
            return
        path = Path(out)
        if check:
            current = path.read_text(encoding="utf-8") if path.exists() else ""
            if current != text:
                raise CommandError(f"{out} is out of date: run siliconie_sdk {'--dart ' if dart else ''}--out {out}")
            self.stdout.write(f"{out} is up to date")
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        self.stdout.write(f"wrote {out}")

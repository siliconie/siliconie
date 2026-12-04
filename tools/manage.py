"""manage.py for the test project, used to make migrations."""
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "packages" / "kernel" / "tests")]
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "testproject.settings")

from django.core.management import execute_from_command_line  # noqa: E402

execute_from_command_line(sys.argv)

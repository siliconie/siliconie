"""Settings for the inspections package's tests: with notifications."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.inspections"]  # noqa: F405

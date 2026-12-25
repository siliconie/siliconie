"""Settings for the remittances package's tests: with giving, whose gifts rules read, and notifications."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.giving", "siliconie.remittances"]  # noqa: F405

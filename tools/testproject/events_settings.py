"""Settings for the events package's tests: on passes, with payments and notifications."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.payments", "siliconie.passes", "siliconie.events"]  # noqa: F405

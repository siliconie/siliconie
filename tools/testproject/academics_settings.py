"""Settings for the academics package's tests: with notifications, so teachers are told."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.academics"]  # noqa: F405

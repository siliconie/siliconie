"""Settings for the activities package's tests: activities with notifications, and contacts as what they are
about."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.contacts", "siliconie.activities"]  # noqa: F405

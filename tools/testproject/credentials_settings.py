"""Settings for the credentials package's tests: credentials with notifications and storage."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.storage", "siliconie.credentials"]  # noqa: F405

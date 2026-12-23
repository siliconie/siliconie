"""Settings for the verification package's tests: verification with notifications and storage."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.storage", "siliconie.verification"]  # noqa: F405

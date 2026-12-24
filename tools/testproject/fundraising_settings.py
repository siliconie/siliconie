"""Settings for the fundraising package's tests: with payments and notifications."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.payments", "siliconie.fundraising"]  # noqa: F405

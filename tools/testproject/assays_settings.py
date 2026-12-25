"""Settings for the assays package's tests: assays with lots and notifications."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.lots", "siliconie.assays"]  # noqa: F405

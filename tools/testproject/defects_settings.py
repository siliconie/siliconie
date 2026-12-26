"""Settings for the defects package's tests: with notifications."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.sitelogs", "siliconie.defects"]  # noqa: F405

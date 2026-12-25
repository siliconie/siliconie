"""Settings for the kitchen package's tests: kitchen on recipes, with notifications."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.recipes", "siliconie.kitchen"]  # noqa: F405

"""Settings for the recipes package's tests."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.recipes"]  # noqa: F405

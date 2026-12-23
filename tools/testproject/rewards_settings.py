"""Settings for the rewards package's tests."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.rewards"]  # noqa: F405

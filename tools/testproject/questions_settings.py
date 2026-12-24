"""Settings for the questions package's tests."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.questions"]  # noqa: F405

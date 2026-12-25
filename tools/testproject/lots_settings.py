"""Settings for the lots package's tests."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.lots"]  # noqa: F405

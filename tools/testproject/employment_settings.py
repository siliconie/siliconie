"""Settings for the employment package's tests: employment with positions and notifications."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.positions", "siliconie.employment"]  # noqa: F405

"""Settings for the goals package's tests: with employment, so managers set and agree goals."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.positions", "siliconie.employment", "siliconie.goals"]  # noqa: F405

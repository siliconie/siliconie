"""Settings for the projects package's tests: with tasks and notifications."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.tasks", "siliconie.projects"]  # noqa: F405

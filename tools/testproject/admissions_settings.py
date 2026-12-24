"""Settings for the admissions package's tests: with academics and notifications, so applicants are told."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.academics", "siliconie.admissions"]  # noqa: F405

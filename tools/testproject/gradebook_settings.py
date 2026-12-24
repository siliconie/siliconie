"""Settings for the gradebook package's tests: with academics, enrolment and notifications."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.academics", "siliconie.enrolment", "siliconie.gradebook"]  # noqa: F405

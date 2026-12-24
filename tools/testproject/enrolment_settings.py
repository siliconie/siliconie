"""Settings for the enrolment package's tests: with academics, admissions and notifications."""
from .notifications_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.academics", "siliconie.admissions", "siliconie.enrolment"]  # noqa: F405

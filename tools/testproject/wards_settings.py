"""Settings for the wards package's tests: with notifications, patients and visits."""
from .visits_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.wards"]  # noqa: F405

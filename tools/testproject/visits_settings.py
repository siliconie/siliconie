"""Settings for the visits package's tests: with notifications and patients."""
from .patients_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.bookings", "siliconie.visits"]  # noqa: F405

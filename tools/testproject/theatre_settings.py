"""Settings for the theatre package's tests: with notifications, patients and visits."""
from .visits_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.theatre"]  # noqa: F405

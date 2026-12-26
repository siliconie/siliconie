"""Settings for the immunisations package's tests: with notifications and patients."""
from .patients_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.immunisations"]  # noqa: F405

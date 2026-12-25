"""Settings for the tours package's tests: tours on billing (with payments and notifications)."""
from .billing_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.tours"]  # noqa: F405

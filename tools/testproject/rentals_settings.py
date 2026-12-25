"""Settings for the rentals package's tests: rentals on billing (with payments and notifications)."""
from .billing_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.rentals"]  # noqa: F405

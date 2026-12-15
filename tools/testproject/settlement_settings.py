"""Settings for the settlement package's tests: settlement with payments for its payouts."""
from .payments_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.settlement"]  # noqa: F405

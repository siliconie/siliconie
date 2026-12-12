"""Settings for the billing package's tests: billing on payments and notifications."""
from .payments_settings import *  # noqa: F401,F403

INSTALLED_APPS = [*INSTALLED_APPS, "siliconie.notifications", "siliconie.billing"]  # noqa: F405
